# BolKhata database

One SQLite file (`/data/bolkhata.db` in Docker). Every table is created on first start, and
columns added in later versions are filled in automatically by `db._migrate()`.

## Tables

| Area | Table | What one row is |
|---|---|---|
| Owner | `businesses` | One business of the owner: a kirana, a hotel, a bar, a store (name, kind, city, GSTIN) |
| Khata | `customers` | A customer with a running udhaar balance |
| Khata | `transactions` | One udhaar, cash sale or payment (balances are recomputed from these) |
| Payments | `accounts` | A bank account / UPI ID / QR code of the shop |
| Payments | `payments` | One incoming UPI / QR / tap-and-pay alert (unique bank reference, so no double counting) |
| Stock | `categories` | Grocery, Dairy, Medicines, Room, Hotel service... |
| Stock | `products` | Everything the business sells: price (MRP, GST included), cost, GST rate, HSN, stock on hand, reorder level. `kind` = `goods` (stock is counted) or `service` (room nights, laundry) |
| Stock | `suppliers` | A supplier with GSTIN (checksum verified) and state code |
| Stock | `purchases` | One delivery / supplier invoice: invoice number and date, total, GST, amount paid at delivery, due date |
| Stock | `purchase_items` | One product line on that invoice: qty, cost, batch number, expiry date |
| Stock | `product_batches` | Stock of one batch still on the shelf (`qty_left`), so expiry can be tracked and the oldest batch sold first |
| Stock | `stock_moves` | The stock ledger: every +/- change with reason (`purchase`, `sale`, `return`, `damage`, `expired`, `adjust`, `transfer`), reference and balance after |
| Stock | `supplier_payments` | Money the owner pays a supplier after delivery (part or full) |
| Sales | `bills` | A counter bill or hotel checkout bill. Gets a bill number only when fully paid (or written to udhaar) |
| Sales | `bill_items` | One line on a bill with rate and GST rate |
| Hotel | `rooms` | A room with type and tariff (the tariff lives on a `service` product) |
| Hotel | `stays` | One guest stay: check-in time, nights, rate, advance, check-out, final bill |
| Hotel | `stay_services` | Room service, laundry, minibar, spa... added during the stay |
| Other | `restock_items` | The shopping list ("Cheeni khatam ho gayi") |

## How the numbers stay correct

- `products.stock_qty` changes only through `inventory.move_stock()`, which writes a `stock_moves` row
  with the balance after the change. The ledger can always explain the stock figure.
- Supplier due = all purchase totals - paid at delivery - `supplier_payments`.
- A bill is completed (number given, stock reduced, sale written to the khata, Excel autosaved) in one
  place, `inventory._complete()`, and only after full payment.
- Sales take stock from the batch that expires first (FEFO).

## Case study (the demo data)

Owner with two businesses in Odisha: a kirana store and Sea View Hotel, Puri.

1. **Delivery.** Utkal Dairy Agency (GSTIN 21ABCFU7310M1Z8) brings 30 packets of Amul Doodh, batch
   B-DL24, expiry 30 Nov, invoice UDA-0912 for Rs 1,440, nothing paid yet.
   Rows: `suppliers` 1, `purchases` 1, `purchase_items` 1, `product_batches` 1, `stock_moves` +30.
2. **Sale.** "Bill banao 4 Amul Doodh, 12 ande", the customer picks UPI. The bill waits until Rs 204
   arrives, then becomes BK-2026-0004. Rows: `bills` 1, `bill_items` 2, `stock_moves` -4 and -12,
   batch B-DL24 left 26, one cash-sale row in `transactions`.
3. **Supplier payment.** "Utkal Dairy ko 500 diye UPI se" adds a `supplier_payments` row and the due drops.
4. **Owner's questions.** "Suppliers ka kitna baaki hai?", "Kya kya expire hone wala hai?",
   "Maggi kitna bacha?", "Kya kya kam hai stock mein?"
5. **Hotel.** Anjali Das checks into room 102 for 3 nights with Rs 2,000 advance. Tea, breakfast and
   laundry go into `stay_services`. At checkout the bill = room nights + 5% GST + services - advance.
   Vikram Singh paid the full room at check-in, so his checkout says "already paid".
   The owner asks: "Sea View mein aaj kitne check-in hue?", "Kaun kaun ruka hai?",
   "Aaj kya services di?", "Checkout pe payment kaise mila?", "Sab business ka aaj ka total batao".

All names, phone numbers and GSTINs in the demo are made up.
