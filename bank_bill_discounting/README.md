# Bank Bill Discounting

Odoo 19 module for the remise d'effets à l'escompte. It records which customer bills were sent to the bank, tracks each bill on its own, and prints the Remise Effets slip.

## Dependencies

- Odoo 19 `account` and `mail`
- No extra Python libraries

## Installation

1. Add the directory that contains `bank_bill_discounting` to the Odoo addons path.
2. Update the apps list.
3. Install **Bank Bill Discounting**.

The module does not modify Odoo core and does not replace the standard payment workflow.

## Configuration

1. On each customer bank account, set the bank and the **Agency**. The agency is the drawee branch printed as *Agence de tiré*.
2. On the company bank account, set the bank, the account number, and the account holder. These three values are printed in the heading of the remise.
3. Open **Accounting → Customers → Bank Bill Discounting → Configuration** as a Bank Bill Discounting manager and select the default company bank account. New requests propose this account. Each request keeps its own copy of the bank details, so a later change of the default does not rewrite an existing slip.
4. Set **Maturity Lead Time** in days. An empty maturity date is filled from the payment date plus this lead time. A payment dated 15/10/2026 with a lead time of 3 days gets 18/10/2026. A maturity date already set on the payment is kept.

## User workflow

1. On the customer payment, fill in **Traite** (the payment memo) and **Drawee Bank Account**. The drawee bank and agency come from that customer account. They are not taken from the company bank stored on an inbound payment. **Maturity Date** can stay empty: the discounting wizard fills it from the payment date plus the configured lead time. A date already entered is kept, and it can still be changed on the wizard line.
2. Open **Accounting → Customers → Bank Bill Discounting → Customer Payments**.
3. Select the receipts and click **Create Discounting Request**.
4. Check the bank account and confirm. The request receives a reference such as `REM/2026/10/0001`, generated from the request date. The number is unique per company. The yearly sequence uses the request date for the year and month in the prefix.
5. Every selected payment is marked **Discount** and **In Progress**, and is linked to the request.
6. A Bank Bill Discounting manager updates **Discount Status** on each line as the bank answers: In Progress, Validated, Rejected, or Cancelled. One line does not change the others. This status is separate from the accounting payment status and does not post, reconcile, or cancel the payment. Nothing sets this status automatically.
7. Once a day, payments still **In Progress** whose maturity date is today or earlier receive a **To-Do**. The accounting person checks with the bank whether the traite was entered, then sets the status by hand. A second to-do is not created while the first one is still open. Recipients are the users set under Configuration, or the company's Bank Bill Discounting managers when that list is empty.
8. Print **Remise Effets** from the request. The PDF is A4 portrait.

Cancelling a request sets its lines and payments to Cancelled, clears the active link, and leaves the accounting entry as it was. Those payments can be added to a later request. A payment cannot sit on two draft or confirmed requests at the same time.

## Access

Open a user and, under Accounting, set **Bank Bill Discounting**:

- Readonly: view requests and print the remise.
- User: select customer payments and create requests.
- Manager: change discount statuses, cancel requests, and open the configuration.

The user still needs access to Accounting or Invoicing to open that menu. Administrator is a manager of this feature by default.

Record rules limit requests to the companies allowed for the user. The same checks are enforced in Python.

## Assumptions

The Concorde Odoo 19 addons and the standard `account.payment` model were inspected before this module was written. There is no existing bill-of-exchange model. Customer receipts are `account.payment` records with payment type *Receive* and partner type *Customer*.

Standard payments do not store a maturity date, a drawee bank, or a drawee agency. This module adds those fields:

- `maturity_date` on the payment
- `drawee_bank_account_id` on the payment, limited to the customer's bank accounts
- `agency` on the customer bank account

**Traite** is the customer payment memo. Editing it updates the memo, and the memo of a posted payment also updates the journal entry reference. A request cannot be created when the memo is empty.

`partner_bank_id` on an inbound payment is the company journal account in standard Odoo, so it is not used as the drawee bank. Empty maturity or drawee data blocks the request instead of being replaced by the payment date or another unrelated field.

The sample file `Remise Effets 02.pdf` was not in the project folder. The report follows the structure required by the specification: title, *A l'escompte*, account heading, seven French columns, total, and the two signature areas.

Eligible payments are inbound customer receipts whose accounting status is not cancelled or rejected. Draft receipts can be submitted. The reference counter restarts each calendar year; the month in `REM/YYYY/MM/####` is the request date.
