-- Read-only integrity checks for the currently selected database.
-- Select the intended test database first. This file contains SELECT statements only.
-- Expected: every violation_count is 0 and each detail query returns no rows.
-- 1. Negative LOT balances are forbidden.
SELECT COUNT(*) AS violation_count
FROM STOCK_LOT
WHERE remain_qty < 0;

-- 2. Current LOT balance must equal the sum of its immutable movements.
SELECT COUNT(*) AS violation_count
FROM (
    SELECT l.lot_id
    FROM STOCK_LOT AS l
    LEFT JOIN STOCK_MOVEMENT AS m ON m.lot_id = l.lot_id
    GROUP BY l.lot_id, l.remain_qty
    HAVING l.remain_qty <> COALESCE(SUM(m.qty_change), 0)
) AS mismatches;

-- 3. Every movement's post-balance must follow the previous movement.
SELECT COUNT(*) AS violation_count
FROM (
    SELECT movement_id, lot_id, qty_change, remain_after,
           LAG(remain_after, 1, 0) OVER (
               PARTITION BY lot_id ORDER BY movement_id
           ) AS previous_remain
    FROM STOCK_MOVEMENT
) AS sequence_rows
WHERE remain_after <> previous_remain + qty_change;

-- 4. RECEIPT_DETAIL normal quantity must have exactly one matching LOT;
--    fully damaged receipts must not create a LOT.
SELECT COUNT(*) AS violation_count
FROM RECEIPT_DETAIL AS d
LEFT JOIN STOCK_LOT AS l ON l.receipt_detail_id = d.receipt_detail_id
LEFT JOIN STOCK_MOVEMENT AS m
       ON m.receipt_detail_id = d.receipt_detail_id AND m.movement_type = 'IN'
WHERE (d.normal_qty > 0 AND (
           l.lot_id IS NULL
        OR l.product_id <> d.product_id
        OR l.received_qty <> d.normal_qty
        OR m.movement_id IS NULL
        OR m.lot_id <> l.lot_id
        OR m.qty_change <> d.normal_qty
    ))
   OR (d.normal_qty = 0 AND (l.lot_id IS NOT NULL OR m.movement_id IS NOT NULL));

-- 5. PO received quantities include both normal and damaged units.
SELECT COUNT(*) AS violation_count
FROM PO_DETAIL AS d
LEFT JOIN (
    SELECT po_detail_id, SUM(received_qty) AS received_qty
    FROM RECEIPT_DETAIL
    WHERE po_detail_id IS NOT NULL
    GROUP BY po_detail_id
) AS r ON r.po_detail_id = d.po_detail_id
WHERE d.received_qty <> COALESCE(r.received_qty, 0);

-- 6. Every sale line must be fully represented by SALE movements across LOTs.
SELECT COUNT(*) AS violation_count
FROM SALE_DETAIL AS d
LEFT JOIN (
    SELECT sale_detail_id, SUM(-qty_change) AS sold_qty
    FROM STOCK_MOVEMENT
    WHERE movement_type = 'SALE'
    GROUP BY sale_detail_id
) AS m ON m.sale_detail_id = d.sale_detail_id
WHERE d.sale_qty <> COALESCE(m.sold_qty, 0);

-- 7. Adjustment, disposal, and completed LOT return must each have a matching movement.
SELECT COUNT(*) AS violation_count
FROM STOCK_ADJUSTMENT AS a
LEFT JOIN STOCK_MOVEMENT AS m ON m.adjust_id = a.adjust_id
WHERE m.movement_id IS NULL
   OR m.lot_id <> a.lot_id
   OR m.movement_type <> 'ADJUST'
   OR m.qty_change <> a.adjust_qty
   OR m.remain_after <> a.after_qty;

SELECT COUNT(*) AS violation_count
FROM DISPOSAL AS d
LEFT JOIN STOCK_MOVEMENT AS m ON m.disposal_id = d.disposal_id
WHERE m.movement_id IS NULL
   OR m.lot_id <> d.lot_id
   OR m.movement_type <> 'DISPOSE'
   OR m.qty_change <> -d.disposal_qty;

SELECT COUNT(*) AS violation_count
FROM RETURN_ORDER AS r
LEFT JOIN STOCK_MOVEMENT AS m ON m.return_id = r.return_id
WHERE r.status = 'DONE'
  AND r.lot_id IS NOT NULL
  AND (m.movement_id IS NULL
       OR m.lot_id <> r.lot_id
       OR m.movement_type <> 'RETURN'
       OR m.qty_change <> -r.return_qty);

-- 8. A PO line must be for an item linked to the PO's supplier.
SELECT COUNT(*) AS violation_count
FROM PO_DETAIL AS d
JOIN PURCHASE_ORDER AS po ON po.po_id = d.po_id
LEFT JOIN SUPPLIER_PRODUCT AS sp
       ON sp.supplier_id = po.supplier_id AND sp.product_id = d.product_id
WHERE sp.product_id IS NULL;

-- 9. The unique barcode key should make this count zero.
SELECT COUNT(*) AS violation_count
FROM (
    SELECT barcode
    FROM PRODUCT
    GROUP BY barcode
    HAVING COUNT(*) > 1
) AS duplicate_barcodes;

-- 10. Required guards must be installed on the live database.
SELECT COUNT(*) AS violation_count
FROM (
    SELECT 'trg_po_detail_supplier_product_bi' AS trigger_name
    UNION ALL SELECT 'trg_po_detail_supplier_product_bu'
    UNION ALL SELECT 'trg_stock_movement_no_update'
    UNION ALL SELECT 'trg_stock_movement_no_delete'
) AS expected
LEFT JOIN information_schema.TRIGGERS AS actual
       ON actual.TRIGGER_SCHEMA = DATABASE()
      AND actual.TRIGGER_NAME = expected.trigger_name
WHERE actual.TRIGGER_NAME IS NULL;

-- 11. Detail rows for receipt movements must agree with the receipt detail.
SELECT COUNT(*) AS violation_count
FROM STOCK_MOVEMENT AS m
JOIN RECEIPT_DETAIL AS d ON d.receipt_detail_id = m.receipt_detail_id
JOIN STOCK_LOT AS l ON l.lot_id = m.lot_id
WHERE m.movement_type <> 'IN'
   OR m.qty_change <> d.normal_qty
   OR m.remain_after <> l.received_qty
   OR m.product_id <> d.product_id;
