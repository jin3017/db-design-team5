-- =========================================================
-- 03_triggers_selected_schema.sql : stock and purchasing integrity triggers
-- Select the intended database in MySQL Workbench before running.
-- =========================================================
-- 발주상세에는 발주서에 지정한 공급업체가 실제로 공급하는 상품만 저장되도록 보장한다.
-- 앱 서비스 검사 외에도 직접 SQL 입력을 막는 DB 규칙이며, 반복 실행해도 안전하다.
DELIMITER $$

DROP TRIGGER IF EXISTS trg_po_detail_supplier_product_bi$$
CREATE TRIGGER trg_po_detail_supplier_product_bi
BEFORE INSERT ON PO_DETAIL
FOR EACH ROW
BEGIN
  DECLARE v_supplier_id INT DEFAULT NULL;
  DECLARE v_linked_product_id INT DEFAULT NULL;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_linked_product_id = NULL;

  SELECT supplier_id INTO v_supplier_id
    FROM PURCHASE_ORDER
    WHERE po_id = NEW.po_id
    FOR UPDATE;

  IF v_supplier_id IS NULL THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = '발주서를 찾을 수 없어 발주상품을 등록할 수 없습니다.';
  END IF;

  SELECT product_id INTO v_linked_product_id
    FROM SUPPLIER_PRODUCT
    WHERE supplier_id = v_supplier_id AND product_id = NEW.product_id
    FOR UPDATE;

  IF v_linked_product_id IS NULL THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = '해당 공급업체와 연결되지 않은 상품은 발주할 수 없습니다.';
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_po_detail_supplier_product_bu$$
CREATE TRIGGER trg_po_detail_supplier_product_bu
BEFORE UPDATE ON PO_DETAIL
FOR EACH ROW
BEGIN
  DECLARE v_supplier_id INT DEFAULT NULL;
  DECLARE v_linked_product_id INT DEFAULT NULL;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_linked_product_id = NULL;

  IF NEW.po_id <> OLD.po_id OR NEW.product_id <> OLD.product_id THEN
    SELECT supplier_id INTO v_supplier_id
      FROM PURCHASE_ORDER
      WHERE po_id = NEW.po_id
      FOR UPDATE;

    IF v_supplier_id IS NULL THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = '발주서를 찾을 수 없어 발주상품을 변경할 수 없습니다.';
    END IF;

    SELECT product_id INTO v_linked_product_id
      FROM SUPPLIER_PRODUCT
      WHERE supplier_id = v_supplier_id AND product_id = NEW.product_id
      FOR UPDATE;

    IF v_linked_product_id IS NULL THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = '해당 공급업체와 연결되지 않은 상품은 발주할 수 없습니다.';
    END IF;
  END IF;
END$$

DROP TRIGGER IF EXISTS trg_stock_movement_no_update$$
CREATE TRIGGER trg_stock_movement_no_update
BEFORE UPDATE ON STOCK_MOVEMENT
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = '재고변동 이력은 수정할 수 없습니다. 조정 이력을 추가하세요.';
END$$

DROP TRIGGER IF EXISTS trg_stock_movement_no_delete$$
CREATE TRIGGER trg_stock_movement_no_delete
BEFORE DELETE ON STOCK_MOVEMENT
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = '재고변동 이력은 삭제할 수 없습니다.';
END$$

DELIMITER ;
