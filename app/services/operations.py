"""Transactional business operations that keep LOT balances and audit rows aligned."""

from app.repositories.sql import transaction


class BusinessError(ValueError):
    """A user-correctable business rule violation."""


def _insert_movement(cursor, *, lot_id, product_id, movement_type, qty_change,
                     remain_after, emp_id, source_column, source_id, reason=None):
    if source_column not in {"receipt_detail_id", "sale_detail_id", "adjust_id", "disposal_id", "return_id"}:
        raise ValueError("Invalid stock movement source")
    cursor.execute(
        "INSERT INTO STOCK_MOVEMENT (lot_id,product_id,movement_type,qty_change,remain_after,moved_by,moved_at,reason,"
        f"{source_column}) VALUES (%s,%s,%s,%s,%s,%s,NOW(),%s,%s)",
        (lot_id,product_id,movement_type,qty_change,remain_after,emp_id,reason,source_id),
    )


def create_purchase_order(emp_id: int, supplier_id: int, po_date: str, items: list[tuple[int, int]]) -> int:
    if not items:
        raise BusinessError("발주할 상품을 한 개 이상 입력해 주세요.")
    if len({product_id for product_id, _ in items}) != len(items):
        raise BusinessError("한 발주서에 같은 상품을 중복 입력할 수 없습니다.")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT trade_status FROM SUPPLIER WHERE supplier_id=%s FOR UPDATE", (supplier_id,))
            supplier = cur.fetchone()
            if not supplier or supplier["trade_status"] != "ACTIVE":
                raise BusinessError("거래 중인 공급업체를 선택해 주세요.")
            cur.execute(
                "INSERT INTO PURCHASE_ORDER (supplier_id, created_by, po_date, status) VALUES (%s,%s,%s,'DRAFT')",
                (supplier_id, emp_id, po_date),
            )
            po_id = cur.lastrowid
            total = 0
            for product_id, qty in items:
                if qty < 1:
                    raise BusinessError("발주 수량은 1개 이상이어야 합니다.")
                cur.execute(
                    "SELECT sp.supply_price, p.product_name FROM SUPPLIER_PRODUCT sp "
                    "JOIN PRODUCT p ON p.product_id=sp.product_id "
                    "WHERE sp.supplier_id=%s AND sp.product_id=%s AND p.sale_status='ON_SALE' FOR UPDATE",
                    (supplier_id, product_id),
                )
                item = cur.fetchone()
                if not item:
                    raise BusinessError(f"상품 ID {product_id}는 해당 공급업체의 거래 상품이 아닙니다.")
                amount = int(item["supply_price"]) * qty
                cur.execute(
                    "INSERT INTO PO_DETAIL (po_id, product_id, order_qty, supply_price, amount) VALUES (%s,%s,%s,%s,%s)",
                    (po_id, product_id, qty, item["supply_price"], amount),
                )
                total += amount
            cur.execute("UPDATE PURCHASE_ORDER SET total_amount=%s WHERE po_id=%s", (total, po_id))
            return po_id


def record_receipt(emp_id: int, receipt_type: str, lines: list[dict], *, supplier_id=None, po_id=None) -> int:
    if receipt_type not in {"PO", "DIRECT", "INITIAL"}:
        raise BusinessError("입고 유형이 올바르지 않습니다.")
    if not lines:
        raise BusinessError("입고 상품을 한 개 이상 입력해 주세요.")
    with transaction() as conn:
        with conn.cursor() as cur:
            po_details = {}
            if receipt_type == "DIRECT":
                if not supplier_id:
                    raise BusinessError("직접입고 공급업체를 선택해 주세요.")
                cur.execute("SELECT trade_status FROM SUPPLIER WHERE supplier_id=%s FOR UPDATE", (supplier_id,))
                supplier = cur.fetchone()
                if not supplier or supplier["trade_status"] != "ACTIVE":
                    raise BusinessError("거래 중인 공급업체를 선택해 주세요.")
            if receipt_type == "PO":
                cur.execute("SELECT status FROM PURCHASE_ORDER WHERE po_id=%s FOR UPDATE", (po_id,))
                po = cur.fetchone()
                if not po or po["status"] not in ("APPROVED", "PARTIAL"):
                    raise BusinessError("승인되었거나 일부 입고된 발주서만 입고할 수 있습니다.")
                detail_ids = [line.get("po_detail_id") for line in lines]
                if None in detail_ids or len(set(detail_ids)) != len(detail_ids):
                    raise BusinessError("발주상세 ID를 각각 한 번씩 입력해 주세요.")
                for detail_id in detail_ids:
                    cur.execute(
                        "SELECT d.*, p.expiry_managed FROM PO_DETAIL d JOIN PRODUCT p ON p.product_id=d.product_id "
                        "WHERE d.po_detail_id=%s AND d.po_id=%s FOR UPDATE",
                        (detail_id, po_id),
                    )
                    detail = cur.fetchone()
                    if not detail:
                        raise BusinessError(f"발주상세 ID {detail_id}가 이 발주서에 없습니다.")
                    po_details[detail_id] = detail
            cur.execute(
                "INSERT INTO RECEIPT (receipt_type, po_id, supplier_id, received_by, received_at) "
                "VALUES (%s,%s,%s,%s,NOW())",
                (receipt_type, po_id if receipt_type == "PO" else None,
                 supplier_id if receipt_type == "DIRECT" else None, emp_id),
            )
            receipt_id = cur.lastrowid
            for line in lines:
                received = int(line.get("received_qty", 0))
                damaged = int(line.get("damaged_qty", 0))
                if received < 1 or damaged < 0 or damaged > received:
                    raise BusinessError("입고수량은 1개 이상이며 파손수량은 입고수량 이하여야 합니다.")
                if receipt_type == "PO":
                    detail = po_details[line["po_detail_id"]]
                    product_id = detail["product_id"]
                    expiry_managed = detail["expiry_managed"]
                    if received + detail["received_qty"] > detail["order_qty"]:
                        raise BusinessError(f"상품 ID {product_id}의 입고수량이 발주수량을 초과합니다.")
                    po_detail_id = detail["po_detail_id"]
                    cur.execute(
                        "UPDATE PO_DETAIL SET received_qty=received_qty+%s WHERE po_detail_id=%s",
                        (received, po_detail_id),
                    )
                else:
                    product_id = int(line["product_id"])
                    po_detail_id = None
                    cur.execute("SELECT expiry_managed FROM PRODUCT WHERE product_id=%s", (product_id,))
                    product = cur.fetchone()
                    if not product:
                        raise BusinessError(f"상품 ID {product_id}가 없습니다.")
                    expiry_managed = product["expiry_managed"]
                    if receipt_type == "DIRECT":
                        cur.execute(
                            "SELECT 1 FROM SUPPLIER_PRODUCT WHERE supplier_id=%s AND product_id=%s",
                            (supplier_id, product_id),
                        )
                        if not cur.fetchone():
                            raise BusinessError(f"상품 ID {product_id}는 선택한 공급업체의 거래상품이 아닙니다.")
                expiry = line.get("expiry_date") or None
                if expiry_managed and expiry is None:
                    raise BusinessError(f"상품 ID {product_id}는 소비기한을 입력해야 합니다.")
                if not expiry_managed and expiry is not None:
                    raise BusinessError(f"상품 ID {product_id}는 소비기한 미관리 상품이므로 날짜를 비워 주세요.")
                cur.execute(
                    "INSERT INTO RECEIPT_DETAIL (receipt_id, po_detail_id, product_id, received_qty, damaged_qty, "
                    "normal_qty, expiry_date, memo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (receipt_id, po_detail_id, product_id, received, damaged, received - damaged,
                     expiry, line.get("memo") or None),
                )
                receipt_detail_id = cur.lastrowid
                normal_qty = received - damaged
                if normal_qty:
                    cur.execute(
                        "INSERT INTO STOCK_LOT (product_id, receipt_detail_id, received_date, expiry_date, received_qty, remain_qty) "
                        "VALUES (%s,%s,CURDATE(),%s,%s,%s)",
                        (product_id, receipt_detail_id, expiry, normal_qty, normal_qty),
                    )
                    lot_id = cur.lastrowid
                    _insert_movement(
                        cur, lot_id=lot_id, product_id=product_id, movement_type="IN", qty_change=normal_qty,
                        remain_after=normal_qty, emp_id=emp_id, source_column="receipt_detail_id",
                        source_id=receipt_detail_id, reason="입고",
                    )
            if receipt_type == "PO":
                cur.execute("SELECT COUNT(*) AS total, SUM(received_qty=order_qty) AS complete FROM PO_DETAIL WHERE po_id=%s", (po_id,))
                counts = cur.fetchone()
                cur.execute("SELECT SUM(received_qty) AS received FROM PO_DETAIL WHERE po_id=%s", (po_id,))
                received_total = cur.fetchone()["received"] or 0
                status = "DONE" if counts["total"] and counts["total"] == counts["complete"] else ("PARTIAL" if received_total else "APPROVED")
                cur.execute("UPDATE PURCHASE_ORDER SET status=%s WHERE po_id=%s", (status, po_id))
            return receipt_id


def adjust_stock(emp_id: int, lot_id: int, after_qty: int, reason_type: str, reason_detail: str | None):
    if after_qty < 0 or reason_type not in {"DAMAGED", "LOST", "MISINPUT", "COUNT", "ETC"}:
        raise BusinessError("조정 수량 또는 사유가 올바르지 않습니다.")
    if reason_type == "ETC" and not reason_detail:
        raise BusinessError("기타 사유를 입력해 주세요.")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT product_id, remain_qty FROM STOCK_LOT WHERE lot_id=%s FOR UPDATE", (lot_id,))
            lot = cur.fetchone()
            if not lot:
                raise BusinessError("재고 LOT을 찾을 수 없습니다.")
            diff = after_qty - lot["remain_qty"]
            if diff == 0:
                raise BusinessError("현재 수량과 다른 수량을 입력해 주세요.")
            cur.execute("UPDATE STOCK_LOT SET remain_qty=%s WHERE lot_id=%s", (after_qty, lot_id))
            cur.execute(
                "INSERT INTO STOCK_ADJUSTMENT (lot_id,before_qty,after_qty,adjust_qty,reason_type,reason_detail,input_method,adjusted_by,adjusted_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,'LOT',%s,NOW())",
                (lot_id, lot["remain_qty"], after_qty, diff, reason_type, reason_detail or None, emp_id),
            )
            adjust_id = cur.lastrowid
            _insert_movement(
                cur, lot_id=lot_id, product_id=lot["product_id"], movement_type="ADJUST", qty_change=diff,
                remain_after=after_qty, emp_id=emp_id, source_column="adjust_id", source_id=adjust_id,
                reason=reason_detail or reason_type,
            )


def dispose_stock(emp_id: int, lot_id: int, qty: int, reason_type: str, reason_detail: str | None):
    if qty < 1 or reason_type not in {"EXPIRED", "SPOILED", "ETC"}:
        raise BusinessError("폐기 수량 또는 사유가 올바르지 않습니다.")
    if reason_type == "ETC" and not reason_detail:
        raise BusinessError("기타 사유를 입력해 주세요.")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT product_id, remain_qty FROM STOCK_LOT WHERE lot_id=%s FOR UPDATE", (lot_id,))
            lot = cur.fetchone()
            if not lot or qty > lot["remain_qty"]:
                raise BusinessError("LOT 재고가 없거나 폐기수량이 현재 재고보다 많습니다.")
            remaining = lot["remain_qty"] - qty
            cur.execute("UPDATE STOCK_LOT SET remain_qty=%s, is_disposed=%s WHERE lot_id=%s", (remaining, remaining == 0, lot_id))
            cur.execute(
                "INSERT INTO DISPOSAL (lot_id,disposal_qty,reason_type,reason_detail,disposed_by,disposed_at) VALUES (%s,%s,%s,%s,%s,NOW())",
                (lot_id, qty, reason_type, reason_detail or None, emp_id),
            )
            disposal_id = cur.lastrowid
            _insert_movement(
                cur, lot_id=lot_id, product_id=lot["product_id"], movement_type="DISPOSE", qty_change=-qty,
                remain_after=remaining, emp_id=emp_id, source_column="disposal_id", source_id=disposal_id,
                reason=reason_detail or reason_type,
            )


def complete_sale(emp_id: int, cart: dict[int, int]) -> int:
    if not cart:
        raise BusinessError("판매할 상품이 없습니다.")
    with transaction() as conn:
        with conn.cursor() as cur:
            products = []
            total = 0
            for product_id, qty in sorted(cart.items()):
                if int(qty) < 1:
                    raise BusinessError("판매수량은 1개 이상이어야 합니다.")
                cur.execute("SELECT product_name, sale_price FROM PRODUCT WHERE product_id=%s AND sale_status='ON_SALE' FOR UPDATE", (product_id,))
                product = cur.fetchone()
                if not product:
                    raise BusinessError(f"상품 ID {product_id}는 판매 중이 아닙니다.")
                cur.execute(
                    "SELECT lot_id, remain_qty FROM STOCK_LOT WHERE product_id=%s AND remain_qty>0 AND is_disposed=FALSE "
                    "AND (expiry_date IS NULL OR expiry_date>=CURDATE()) ORDER BY expiry_date IS NULL, expiry_date, received_date, lot_id FOR UPDATE",
                    (product_id,),
                )
                lots = list(cur.fetchall())
                available = sum(row["remain_qty"] for row in lots)
                if available < int(qty):
                    raise BusinessError(f"{product['product_name']} 판매가능 재고가 부족합니다. (현재 {available}개)")
                amount = int(product["sale_price"]) * int(qty)
                total += amount
                products.append((product_id, int(qty), int(product["sale_price"]), amount, lots))
            cur.execute("INSERT INTO SALE (sold_by,sold_at,total_amount) VALUES (%s,NOW(),%s)", (emp_id, total))
            sale_id = cur.lastrowid
            for product_id, qty, price, amount, lots in products:
                cur.execute(
                    "INSERT INTO SALE_DETAIL (sale_id,product_id,sale_qty,unit_price,amount) VALUES (%s,%s,%s,%s,%s)",
                    (sale_id, product_id, qty, price, amount),
                )
                sale_detail_id = cur.lastrowid
                left = qty
                for lot in lots:
                    if not left:
                        break
                    used = min(left, int(lot["remain_qty"]))
                    remaining = int(lot["remain_qty"]) - used
                    cur.execute("UPDATE STOCK_LOT SET remain_qty=%s WHERE lot_id=%s", (remaining, lot["lot_id"]))
                    _insert_movement(
                        cur, lot_id=lot["lot_id"], product_id=product_id, movement_type="SALE", qty_change=-used,
                        remain_after=remaining, emp_id=emp_id, source_column="sale_detail_id", source_id=sale_detail_id,
                        reason=f"판매 #{sale_id}",
                    )
                    left -= used
            return sale_id


def complete_supplier_return(emp_id: int, return_id: int):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM RETURN_ORDER WHERE return_id=%s FOR UPDATE", (return_id,))
            ret = cur.fetchone()
            if not ret or ret["status"] != "APPROVED" or not ret["lot_id"]:
                raise BusinessError("승인된 LOT 반품만 완료할 수 있습니다.")
            cur.execute("SELECT product_id, remain_qty FROM STOCK_LOT WHERE lot_id=%s FOR UPDATE", (ret["lot_id"],))
            lot = cur.fetchone()
            if not lot or lot["product_id"] != ret["product_id"] or ret["return_qty"] > lot["remain_qty"]:
                raise BusinessError("반품수량보다 LOT 재고가 부족합니다.")
            remaining = lot["remain_qty"] - ret["return_qty"]
            cur.execute("UPDATE STOCK_LOT SET remain_qty=%s WHERE lot_id=%s", (remaining, ret["lot_id"]))
            cur.execute("UPDATE RETURN_ORDER SET status='DONE', completed_at=NOW() WHERE return_id=%s", (return_id,))
            _insert_movement(
                cur, lot_id=ret["lot_id"], product_id=ret["product_id"], movement_type="RETURN",
                qty_change=-ret["return_qty"], remain_after=remaining, emp_id=emp_id,
                source_column="return_id", source_id=return_id, reason=f"공급업체 반품 #{return_id}",
            )
