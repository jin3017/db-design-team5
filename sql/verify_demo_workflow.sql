-- Read-only verification for the demo workflow.
-- This file contains SELECT statements only; it does not insert, update, or delete data.
USE team5_db;

-- 1. Category and product master data
SELECT
    c.category_name,
    p.product_id,
    p.product_name,
    p.barcode,
    p.purchase_price,
    p.sale_price,
    p.safety_stock
FROM PRODUCT AS p
JOIN CATEGORY AS c ON c.category_id = p.category_id
WHERE p.barcode = 'DEMO202612020001';

-- 2. Supplier and supplier-product link
SELECT
    s.supplier_id,
    s.supplier_name,
    sp.product_id,
    sp.supply_price
FROM SUPPLIER AS s
JOIN SUPPLIER_PRODUCT AS sp ON sp.supplier_id = s.supplier_id
JOIN PRODUCT AS p ON p.product_id = sp.product_id
WHERE p.barcode = 'DEMO202612020001';

-- 3. Purchase order and received quantity
SELECT
    po.po_id,
    po.status,
    po.total_amount,
    d.order_qty,
    d.received_qty,
    d.supply_price
FROM PURCHASE_ORDER AS po
JOIN PO_DETAIL AS d ON d.po_id = po.po_id
JOIN PRODUCT AS p ON p.product_id = d.product_id
WHERE p.barcode = 'DEMO202612020001'
ORDER BY po.po_id DESC;

-- 4. Receipt details and LOT balance
SELECT
    r.receipt_id,
    rd.received_qty,
    rd.damaged_qty,
    rd.normal_qty,
    rd.expiry_date,
    l.lot_id,
    l.received_qty AS lot_received_qty,
    l.remain_qty
FROM RECEIPT AS r
JOIN RECEIPT_DETAIL AS rd ON rd.receipt_id = r.receipt_id
JOIN PRODUCT AS p ON p.product_id = rd.product_id
LEFT JOIN STOCK_LOT AS l ON l.receipt_detail_id = rd.receipt_detail_id
WHERE p.barcode = 'DEMO202612020001'
ORDER BY r.receipt_id DESC;

-- 5. Sale header and line item
SELECT
    s.sale_id,
    s.sold_at,
    s.total_amount,
    d.sale_qty,
    d.unit_price,
    d.amount
FROM SALE AS s
JOIN SALE_DETAIL AS d ON d.sale_id = s.sale_id
JOIN PRODUCT AS p ON p.product_id = d.product_id
WHERE p.barcode = 'DEMO202612020001'
ORDER BY s.sale_id DESC;

-- 6. Stock movement ledger; IN +10 and SALE -2 should finish at 8.
SELECT
    m.movement_type,
    m.qty_change,
    m.remain_after,
    m.moved_at,
    m.reason
FROM STOCK_MOVEMENT AS m
JOIN PRODUCT AS p ON p.product_id = m.product_id
WHERE p.barcode = 'DEMO202612020001'
ORDER BY m.movement_id;

-- 7. Reconcile current LOT quantity to its movement ledger; difference should be 0.
SELECT
    p.product_name,
    l.lot_id,
    l.received_qty,
    l.remain_qty,
    COALESCE(SUM(m.qty_change), 0) AS movement_balance,
    l.remain_qty - COALESCE(SUM(m.qty_change), 0) AS difference
FROM PRODUCT AS p
JOIN STOCK_LOT AS l ON l.product_id = p.product_id
LEFT JOIN STOCK_MOVEMENT AS m ON m.lot_id = l.lot_id
WHERE p.barcode = 'DEMO202612020001'
GROUP BY p.product_name, l.lot_id, l.received_qty, l.remain_qty;

-- 8. Global negative-stock check; expected result is 0.
SELECT COUNT(*) AS negative_lot_count
FROM STOCK_LOT
WHERE remain_qty < 0;
