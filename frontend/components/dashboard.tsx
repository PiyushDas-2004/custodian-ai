"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  ClipboardCheck,
  FileStack,
  FlaskConical,
  ScanSearch,
  ShieldCheck,
  UploadCloud,
  WalletCards,
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  BarChart,
} from "recharts";
import {
  api,
  date,
  field,
  Invoice,
  label,
  money,
  Overview,
  Page,
  post,
  Session,
} from "@/lib/api";
import { Badge, Empty, ErrorMessage, Loading, Section } from "./ui";

const outcomeGroups = [
  { name: "Paid", key: "paid", color: "#087f69" },
  { name: "Review", key: "awaiting_approval", color: "#b66a27" },
  { name: "Needs info", key: "needs_information", color: "#94a4b5" },
  { name: "Rejected", key: "rejected", color: "#be6265" },
  { name: "In progress", key: "processing", color: "#5279a7" },
  { name: "Queued", key: "queued", color: "#718898" },
  { name: "Failed", key: "failed", color: "#ba7a8c" },
];

function InvoiceSummary({
  invoice,
  onOpen,
}: {
  invoice: Invoice;
  onOpen: () => void;
}) {
  return (
    <tr>
      <td>
        <button className="invoice-link" onClick={onOpen}>
          <span className="file-tile">
            <FileStack size={16} />
          </span>
          <span>
            <strong>
              {field(invoice.extracted, "invoice_number") || invoice.filename}
            </strong>
            <small>{invoice.filename}</small>
          </span>
        </button>
      </td>
      <td>
        {field(invoice.extracted, "vendor_name", "vendor_id", "vendor") || "—"}
      </td>
      <td className="numeric">
        {money(
          field(invoice.extracted, "total_amount", "total"),
          field(invoice.extracted, "currency"),
        )}
      </td>
      <td>
        <Badge value={invoice.status} />
      </td>
      <td>
        <button
          className="icon-button"
          aria-label={"View " + invoice.filename}
          onClick={onOpen}
        >
          <ArrowUpRight size={16} />
        </button>
      </td>
    </tr>
  );
}

export function Dashboard({
  overview,
  session,
  canUpload,
  canSeed,
  onUpload,
  onInvoice,
  onNavigate,
  onUpdated,
}: {
  overview: Overview;
  session: Session;
  canUpload: boolean;
  canSeed: boolean;
  onUpload: () => void;
  onInvoice: (id: string) => void;
  onNavigate: (
    key: "invoices" | "approvals" | "payments" | "governance" | "fraud",
  ) => void;
  onUpdated: (message: string) => void;
}) {
  const recent = useQuery({
    queryKey: ["recent-invoices"],
    queryFn: () =>
      api<Page<Invoice>>("/invoices?limit=6&offset=0", session.token),
    refetchInterval: 5000,
  });
  const seed = useMutation({
    mutationFn: () => api("/demo/seed", session.token, post({})),
    onSuccess: () =>
      onUpdated("Sample invoices added to the processing queue."),
  });

  const counts = overview.counts;
  const operating = !overview.stopped;
  const risk = overview.risk_counts ?? {};
  const riskCounts = [
    { label: "Low", count: risk.low ?? 0, color: "#087f69" },
    { label: "Medium", count: risk.medium ?? 0, color: "#c47a34" },
    {
      label: "High",
      count: (risk.high ?? 0) + (risk.critical ?? 0),
      color: "#be6265",
    },
  ];
  const assessments = riskCounts.reduce(
    (total, entry) => total + entry.count,
    0,
  );
  const stats = [
    {
      title: "Invoices",
      value: overview.invoice_count.toLocaleString(),
      note: "All submitted records",
      icon: FileStack,
      tone: "teal",
      href: "invoices",
    },
    {
      title: "Awaiting approval",
      value: (counts.awaiting_approval ?? 0).toLocaleString(),
      note: "In the human review queue",
      icon: ClipboardCheck,
      tone: "orange",
      href: "approvals",
    },
    {
      title: "High-risk invoices",
      value: riskCounts[2].count.toLocaleString(),
      note: "High or critical risk band",
      icon: ScanSearch,
      tone: "rose",
      href: "fraud",
    },
    {
      title: "Simulated payments",
      value: money(overview.paid_total),
      note: (counts.paid ?? 0) + " invoices paid",
      icon: WalletCards,
      tone: "blue",
      href: "payments",
    },
  ] as const;
  const results = outcomeGroups.map(({ name, key, color }) => ({
    name,
    value: counts[key] ?? 0,
    color,
  }));
  const barMax = Math.max(...results.map(({ value }) => value), 1);
  const completed = overview.agent_counts?.completed ?? 0;
  const agentTotal = completed + (overview.agent_counts?.failed ?? 0);
  const successRate = agentTotal
    ? Math.round((completed / agentTotal) * 100) + "%"
    : "—";

  return (
    <>
      <div className="page-heading overview-heading">
        <div>
          <div className="section-kicker">Accounts payable</div>
          <h1>Operations overview</h1>
          <p>
            Track invoice decisions, review priorities, and sandbox payments.
          </p>
        </div>
        {canUpload && (
          <button className="button primary" onClick={onUpload}>
            <UploadCloud size={18} /> Upload invoices
          </button>
        )}
      </div>
      <section className="status-banner" aria-label="Workflow status">
        <div className="status-pattern" aria-hidden="true" />
        <div className="banner-icon">
          <ShieldCheck size={28} strokeWidth={1.6} />
        </div>
        <div className="banner-copy">
          <span>
            <i className={operating ? "online-dot" : "waiting-dot"} />{" "}
            {operating ? "PROCESSING ENABLED" : "WORKFLOWS STOPPED"}
          </span>
          <h2>
            {operating
              ? "Governed invoice operations"
              : "Payment operations paused"}
          </h2>
          <p>
            {operating
              ? "Policy checks, approval routing, and sandbox ledger controls are active."
              : "Workflow controls must be re-enabled before new payments can post."}
          </p>
        </div>
        <button
          className="banner-button"
          onClick={() => onNavigate("governance")}
        >
          View controls <ArrowRight size={16} />
        </button>
      </section>

      <div className="stats-grid">
        {stats.map(({ title, value, note, icon: Icon, tone, href }) => (
          <button
            className="stat-card"
            key={title}
            onClick={() => onNavigate(href)}
          >
            <div className="stat-top">
              <span className={"stat-icon " + tone}>
                <Icon size={18} strokeWidth={1.8} />
              </span>
              <ArrowUpRight size={16} className="stat-arrow" />
            </div>
            <span className="stat-label">{title}</span>
            <strong>{value}</strong>
            <small>{note}</small>
          </button>
        ))}
      </div>

      <div className="dashboard-split">
        <Section
          title="Workflow outcomes"
          note="Invoice count by current processing status"
          action={<span className="quiet-tag">All invoices</span>}
        >
          {overview.invoice_count > 0 ? (
            <div
              className="chart"
              role="img"
              aria-label={results
                .map(({ name, value }) => name + ": " + value)
                .join(", ")}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <BarChart
                  data={results}
                  margin={{ top: 8, right: 12, left: -24, bottom: 0 }}
                >
                  <CartesianGrid
                    vertical={false}
                    stroke="var(--border)"
                    strokeDasharray="3 4"
                  />
                  <XAxis
                    dataKey="name"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fill: "var(--muted)", fontSize: 11 }}
                    interval={0}
                  />
                  <YAxis
                    allowDecimals={false}
                    axisLine={false}
                    tickLine={false}
                    domain={[0, barMax]}
                    tick={{ fill: "var(--muted)", fontSize: 11 }}
                  />
                  <Tooltip
                    cursor={{ fill: "var(--quiet)" }}
                    contentStyle={{
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      background: "var(--panel)",
                      color: "var(--text)",
                    }}
                  />
                  <Bar
                    dataKey="value"
                    name="Invoices"
                    isAnimationActive={false}
                    radius={[5, 5, 0, 0]}
                    maxBarSize={38}
                  >
                    {results.map(({ name, color }) => (
                      <Cell key={name} fill={color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty title="No invoice activity">
              Upload an invoice or add the demo set to populate the chart.
            </Empty>
          )}
        </Section>
        <Section
          title="Fraud risk"
          note="Risk bands across assessed invoices"
          action={<span className="quiet-tag">{assessments} scored</span>}
        >
          {assessments ? (
            <div className="risk-summary">
              <div className="risk-strip" aria-hidden="true">
                {riskCounts.map((item) => (
                  <div
                    key={item.label}
                    style={{
                      flexGrow: item.count,
                      backgroundColor: item.color,
                    }}
                  />
                ))}
              </div>
              {riskCounts.map((item) => (
                <div className="risk-line" key={item.label}>
                  <span
                    className="risk-dot"
                    style={{ backgroundColor: item.color }}
                  />
                  {item.label}
                  <strong>{item.count}</strong>
                </div>
              ))}
            </div>
          ) : (
            <Empty title="No assessments yet">
              Risk bands appear after an invoice completes assessment.
            </Empty>
          )}
        </Section>
      </div>

      <Section
        title="Recent invoices"
        note={
          recent.data?.items[0]
            ? "Latest submission " + date(recent.data.items[0].created_at)
            : "Invoice activity will appear here as workflows run."
        }
        action={
          <button
            className="button ghost"
            onClick={() => onNavigate("invoices")}
          >
            All invoices <ArrowRight size={16} />
          </button>
        }
      >
        {recent.isPending && <Loading />}
        <ErrorMessage error={recent.error || seed.error} />
        {recent.data?.items.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Invoice</th>
                  <th scope="col">Vendor</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Status</th>
                  <th scope="col">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {recent.data.items.map((invoice) => (
                  <InvoiceSummary
                    key={invoice.id}
                    invoice={invoice}
                    onOpen={() => onInvoice(invoice.id)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          recent.data && (
            <Empty title="No invoices submitted">
              {canUpload ? (
                <>
                  {canSeed
                    ? "Start with a synthetic invoice or generate the sample submission set."
                    : "Upload a synthetic invoice to begin processing."}
                </>
              ) : (
                <>
                  Switch to a finance operator session to submit a synthetic
                  invoice.
                </>
              )}
            </Empty>
          )
        )}
        {recent.data && !recent.data.items.length && canSeed && (
          <div className="sample-actions">
            <button
              className="button secondary"
              disabled={seed.isPending}
              onClick={() => seed.mutate()}
            >
              <FlaskConical size={16} />
              {seed.isPending ? "Adding samples…" : "Add sample invoices"}
            </button>
          </div>
        )}
      </Section>

      <div className="dashboard-foot">
        <span>
          <ArrowDownRight size={15} /> {overview.audit_count.toLocaleString()}{" "}
          audit events
        </span>
        <span>{label(overview.engine)} workflow engine</span>
      </div>
      <dl className="field-grid dashboard-metrics">
        <div>
          <dt>Avg. processing time</dt>
          <dd>
            {overview.average_processing_ms == null
              ? "—"
              : overview.average_processing_ms + " ms"}
          </dd>
        </div>
        <div>
          <dt>Agent stage success rate</dt>
          <dd>{successRate}</dd>
        </div>
        <div>
          <dt>Model tokens</dt>
          <dd>{overview.model_tokens?.toLocaleString() ?? "—"}</dd>
        </div>
        <div>
          <dt>Estimated model cost</dt>
          <dd>{money(overview.estimated_model_cost_usd)}</dd>
        </div>
      </dl>
    </>
  );
}
