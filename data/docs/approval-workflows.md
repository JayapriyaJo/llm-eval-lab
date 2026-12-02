# Approval Workflows

Approval workflows decide who must approve an expense or purchase order before it is processed.

By default, every request goes to the submitter's **line manager**, who must have the Approver role.

Administrators can add extra steps under **Admin > Approval Workflows**. Common rules are:

- Expenses over 500 EUR also need Finance approval.
- Purchase orders over 5,000 EUR also need an Administrator's approval.

Approvers see pending items under **Approvals > Waiting for Me**. For each item they can **Approve**, **Reject** (a comment is required) or **Send Back** for changes.

If an approver does nothing for 5 business days, the request is escalated automatically to the next approver in the chain.

Approvers who will be away can set a delegate under **Settings > Out of Office**. The delegate receives their approvals until the end date.

You can never approve your own request.
