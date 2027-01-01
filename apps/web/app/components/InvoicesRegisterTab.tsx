import { ReceiptQueue } from "../engagement";
import { InvoiceReturns } from "../invoice-returns";
import { Panel, Empty } from "../ui";
import { api, money } from "../api";
import type { ActiveSession } from "../hooks/useSession";

type Props = {
  session: Pick<
    ActiveSession,
    | "view"
    | "tenant"
    | "invoices"
    | "setNotice"
    | "lastReceipt"
    | "setLastReceipt"
    | "canManage"
    | "tell"
    | "refresh"
  >;
};

export function InvoicesRegisterTab({ session }: Props) {
  const {
    view,
    tenant,
    invoices,
    setNotice,
    lastReceipt,
    setLastReceipt,
    canManage,
    tell,
    refresh,
  } = session;

  return (
    <>
      {view === "Invoices" && (
        <Panel
          title="Invoice register"
          action={
            <a
              className="button"
              href="/api/v1/export/invoices.csv"
              onClick={async (event) => {
                event.preventDefault();
                try {
                  const response = await fetch(
                    "/api/v1/export/invoices.csv",
                    { headers: { "X-Tenant": tenant } },
                  );
                  if (!response.ok) throw new Error("Export failed");
                  const url = URL.createObjectURL(await response.blob());
                  const link = document.createElement("a");
                  link.href = url;
                  link.download = "invoices.csv";
                  link.click();
                  URL.revokeObjectURL(url);
                } catch (reason) {
                  tell(reason);
                }
              }}
            >
              Export CSV ↓
            </a>
          }
        >
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Invoice</th>
                  <th>Date</th>
                  <th>Amount</th>
                  <th>Payment</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.number}</strong>
                    </td>
                    <td>{row.snapshot.issued_on}</td>
                    <td>{money(row.total_minor)}</td>
                    <td>
                      {row.refunded_minor
                        ? row.refunded_minor === row.total_minor
                          ? "Fully returned"
                          : "Partially returned"
                        : row.payment_status.replaceAll("_", " ")}
                    </td>
                    <td className="table-actions">
                      <button
                        onClick={async () => {
                          try {
                            const link = await api<{
                              receipt_token: string;
                            }>(
                              "/invoices/" + row.id + "/receipt-link",
                              { method: "POST" },
                              tenant,
                            );
                            setLastReceipt(link.receipt_token);
                            setNotice(
                              "New receipt link created. Previous link has expired.",
                            );
                          } catch (reason) {
                            tell(reason);
                          }
                        }}
                      >
                        Receipt
                      </button>
                      <ReceiptQueue
                        key={tenant + row.id}
                        tenant={tenant}
                        id={row.id}
                      />
                      {canManage && (
                        <InvoiceReturns
                          key={tenant + row.id + row.refunded_minor}
                          invoice={row}
                          tenant={tenant}
                          onChanged={refresh}
                        />
                      )}
                      {canManage && !row.refunded_minor && (
                        <button
                          onClick={async () => {
                            const reason = window.prompt(
                              "Reason for full return. Sellable stock will be restored. Record any cash payout separately.",
                            );
                            if (!reason) return;
                            try {
                              await api(
                                "/invoices/" + row.id + "/refund",
                                {
                                  method: "POST",
                                  body: JSON.stringify({
                                    reason,
                                    restock: true,
                                  }),
                                  headers: {
                                    "Idempotency-Key": crypto.randomUUID(),
                                  },
                                },
                                tenant,
                              );
                              await refresh();
                              setNotice(
                                "Return recorded and stock restored. Check payout status under Returns.",
                              );
                            } catch (reason) {
                              tell(reason);
                            }
                          }}
                        >
                          Refund
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!invoices.length && (
            <Empty>Issued invoices will appear here.</Empty>
          )}
          {lastReceipt && (
            <p className="receipt-link">
              <a
                href={"/r/" + lastReceipt}
                target="_blank"
                rel="noreferrer"
              >
                Open latest receipt link →
              </a>
            </p>
          )}
        </Panel>
      )}
    </>
  );
}
