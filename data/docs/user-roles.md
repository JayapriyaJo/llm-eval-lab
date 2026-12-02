# User Roles and Permissions

Every LedgerLeaf user has exactly one role. The role controls what they can see and do.

| Role | What they can do |
|------|------------------|
| Employee | Submit and view their own expenses |
| Approver | Everything an Employee can do, plus approve or reject requests assigned to them |
| Finance | Create and pay invoices, manage purchase orders, view all expenses |
| Administrator | Manage users, roles, approval workflows and company settings |

New users are given the **Employee** role by default.

Only an Administrator can change a user's role. Go to **Admin > Users**, select the user, and choose a new role from the **Role** drop-down. The change takes effect the next time the user signs in.

A company must always have at least one Administrator. LedgerLeaf will not let you remove the Administrator role from the last remaining Administrator.

Deactivated users keep their history, but they cannot sign in and do not count towards your licence.
