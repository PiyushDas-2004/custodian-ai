"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  CheckCircle2,
  Download,
  FileStack,
  Search,
  ShieldCheck,
  UploadCloud,
  X,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  api,
  date,
  Decision,
  field,
  Invoice,
  label,
  money,
  Page,
  post,
  request,
  roleLabels,
  Session,
  tableUrl,
} from "@/lib/api";
import { Badge, Empty, ErrorMessage, Loading, Pagination, Section } from "./ui";

const pageSize = 12;
const statuses = [
  "queued",
  "processing",
  "awaiting_approval",
  "needs_information",
  "rejected",
  "paid",
  "failed",
  "reversed",
];
const stage = ["queued", "processing", "awaiting_approval", "paid"];
const stageLabels = ["Received", "Processing", "Authorization", "Paid"];
const decisions: Record<Decision, string> = {
  approve: "Approve",
  reject: "Reject",
  request_info: "Request more information",
  escalate: "Escalate to compliance",
};

export function InvoiceList({
  session,
  mode,
  onInvoice,
}: {
  session: Session;
  mode: "invoices" | "approvals" | "fraud";
  onInvoice: (id: string) => void;
}) {
  const [page, setPage] = useState(0);
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const invoices = useQuery({
    queryKey: ["invoices", mode, page, search, status],
    queryFn: () =>
      api<Page<Invoice>>(
        tableUrl("/invoices", {
          limit: pageSize,
          offset: page * pageSize,
          q: search,
          status: mode === "approvals" ? "awaiting_approval" : status,
          flagged: mode === "fraud" ? "true" : undefined,
        }),
        session.token,
      ),
    refetchInterval: 4000,
  });
  const items = (invoices.data?.items ?? []).filter(
    (item) => mode !== "fraud" || item.risk,
  );
  return (
    <Section
      title={
        mode === "invoices"
          ? "Submitted invoices"
          : mode === "approvals"
            ? "Pending decisions"
            : "Flagged invoices"
      }
      note={
        mode === "approvals"
          ? "Open an invoice to inspect evidence before recording a decision."
          : mode === "fraud"
            ? "Inspect risk signals, evidence, and the latest routing decision."
            : "Track progress from intake to ledger posting."
      }
    >
      <div className="table-tools">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            setSearch(input.trim());
            setPage(0);
          }}
        >
          <label className="search-box">
            <Search size={17} />
            <span className="sr-only">Search invoices</span>
            <input
              placeholder="Search invoices…"
              value={input}
              onChange={(event) => {
                setInput(event.target.value);
                if (!event.target.value) {
                  setSearch("");
                  setPage(0);
                }
              }}
            />
          </label>
          <button className="button secondary">Search</button>
        </form>
        {mode === "invoices" && (
          <label>
            <span className="sr-only">Filter by status</span>
            <select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(0);
              }}
            >
              <option value="">All statuses</option>
              {statuses.map((item) => (
                <option key={item} value={item}>
                  {label(item)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {invoices.isPending && <Loading />}
      <ErrorMessage error={invoices.error} />
      {invoices.data && !items.length && (
        <Empty
          title={
            mode === "approvals"
              ? "No pending decisions"
              : mode === "fraud"
                ? "No risk findings"
                : "No matching invoices"
          }
        >
          Any invoices that match these filters will appear here.
        </Empty>
      )}
      {items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Invoice</th>
                <th scope="col">Vendor</th>
                <th scope="col">Submitted</th>
                <th scope="col">Amount</th>
                <th scope="col">Risk</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((invoice) => (
                <tr key={invoice.id}>
                  <td>
                    <button
                      className="invoice-link"
                      onClick={() => onInvoice(invoice.id)}
                    >
                      <span className="file-tile">
                        <FileStack size={17} />
                      </span>
                      <span>
                        <strong>
                          {field(invoice.extracted, "invoice_number") ||
                            invoice.filename}
                        </strong>
                        <small>{invoice.filename}</small>
                      </span>
                    </button>
                  </td>
                  <td>
                    {field(
                      invoice.extracted,
                      "vendor_name",
                      "vendor_id",
                      "vendor",
                    ) || "—"}
                  </td>
                  <td>{date(invoice.created_at)}</td>
                  <td className="numeric">
                    {money(
                      field(invoice.extracted, "total_amount", "total"),
                      field(invoice.extracted, "currency"),
                    )}
                  </td>
                  <td>
                    <Badge value={invoice.risk?.category} />
                  </td>
                  <td>
                    <Badge value={invoice.status} />
                  </td>
                  <td>
                    <button
                      className="icon-button"
                      aria-label={"View " + invoice.filename}
                      onClick={() => onInvoice(invoice.id)}
                    >
                      <ArrowUpRight size={17} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {invoices.data && (
        <Pagination
          page={page}
          size={pageSize}
          total={invoices.data.total}
          onChange={setPage}
        />
      )}
    </Section>
  );
}

function Modal({
  children,
  onClose,
  title,
  className = "",
}: {
  children: ReactNode;
  onClose: () => void;
  title: string;
  className?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className={"modal " + className}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <header className="modal-head">
        <h2>{title}</h2>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label={"Close " + title}
        >
          <X size={22} />
        </button>
      </header>
      {children}
    </dialog>
  );
}

export function UploadDialog({
  session,
  onClose,
  onUpdated,
}: {
  session: Session;
  onClose: () => void;
  onUpdated: (message: string) => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [issues, setIssues] = useState<string[]>([]);
  const upload = useMutation({
    mutationFn: async () => {
      const failed: { file: File; error: string }[] = [];
      let succeeded = 0;
      for (const file of files) {
        try {
          const body = new FormData();
          body.append("file", file);
          await request("/invoices", session.token, { method: "POST", body });
          succeeded++;
        } catch (error) {
          failed.push({
            file,
            error:
              file.name +
              " · " +
              (error instanceof Error ? error.message : "Upload failed."),
          });
        }
      }
      return { failed, succeeded };
    },
    onSuccess: ({ failed, succeeded }) => {
      if (succeeded > 0)
        onUpdated(
          succeeded === 1
            ? "Invoice queued for processing."
            : succeeded + " invoices queued for processing.",
        );
      if (!failed.length) onClose();
      else {
        setIssues(failed.map(({ error }) => error));
        setFiles(failed.map(({ file }) => file));
      }
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (files.length) upload.mutate();
  }

  return (
    <Modal title="Upload invoices" onClose={onClose}>
      <form className="modal-body upload-form" onSubmit={submit}>
        <p>
          Choose synthetic PDF, PNG, or JPEG invoices. You can submit up to 20
          files at a time.
        </p>
        <label className="upload-zone">
          <UploadCloud size={28} />
          <strong>Select invoice files</strong>
          <input
            type="file"
            aria-label="Invoice files"
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            multiple
            disabled={upload.isPending}
            onChange={(event) => {
              const selected = Array.from(event.target.files ?? []);
              setIssues(
                selected.length > 20 ? ["Select 20 files or fewer."] : [],
              );
              setFiles(selected.length > 20 ? [] : selected);
            }}
          />
        </label>
        {files.length > 0 && (
          <ul className="file-list">
            {files.map((file) => (
              <li key={file.name + file.lastModified}>
                <FileStack size={15} /> {file.name}
              </li>
            ))}
          </ul>
        )}
        {issues.length > 0 && (
          <ul className="error-box" role="alert">
            {issues.map((issue) => (
              <li key={issue}>{issue}</li>
            ))}
          </ul>
        )}
        <ErrorMessage error={upload.error} />
        <div className="modal-actions">
          <button type="button" className="button ghost" onClick={onClose}>
            Close
          </button>
          <button
            className="button primary"
            type="submit"
            disabled={!files.length || upload.isPending}
          >
            <UploadCloud size={17} />
            {upload.isPending
              ? "Uploading…"
              : files.length
                ? "Upload " +
                  files.length +
                  (files.length === 1 ? " invoice" : " invoices")
                : "Upload invoices"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function InvoiceFields({ invoice }: { invoice: Invoice }) {
  const extracted = invoice.extracted;
  if (!extracted)
    return (
      <Empty title="Extraction pending">
        Structured fields appear after document processing.
      </Empty>
    );
  const invoiceFields = [
    ["Invoice number", field(extracted, "invoice_number")],
    ["Vendor", field(extracted, "vendor_name", "vendor_id", "vendor")],
    [
      "Purchase order",
      field(extracted, "purchase_order_number", "po_number", "purchase_order"),
    ],
    ["Currency", field(extracted, "currency")],
    ["Invoice date", field(extracted, "invoice_date")],
    ["Due date", field(extracted, "due_date")],
    ["Taxes", field(extracted, "taxes", "tax")],
    ["Discount", field(extracted, "discounts", "discount")],
    ["Total", field(extracted, "total_amount", "total")],
  ];
  const lines = extracted.line_items ?? extracted.items;
  return (
    <>
      <dl className="field-grid">
        {invoiceFields.map(([title, value]) => (
          <div key={title}>
            <dt>{title}</dt>
            <dd>{value || "—"}</dd>
          </div>
        ))}
      </dl>
      {Array.isArray(lines) && lines.length > 0 && (
        <details className="record-details">
          <summary>Line items ({lines.length})</summary>
          <pre>{JSON.stringify(lines, null, 2)}</pre>
        </details>
      )}
    </>
  );
}

export function InvoiceDrawer({
  id,
  session,
  onClose,
  onUpdated,
}: {
  id: string;
  session: Session;
  onClose: () => void;
  onUpdated: (message: string) => void;
}) {
  const [action, setAction] = useState<Decision>("approve");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<{ url: string; kind: string } | null>(
    null,
  );
  const [previewError, setPreviewError] = useState<Error | null>(null);
  const invoice = useQuery({
    queryKey: ["invoice", id, session.tenant, session.subject, session.role],
    queryFn: () => api<Invoice>("/invoices/" + id, session.token),
    refetchInterval: (query) =>
      ["queued", "processing"].includes(query.state.data?.status ?? "")
        ? 1500
        : false,
  });
  const review = useMutation({
    mutationFn: (decision: Decision) =>
      api(
        "/invoices/" + id + "/decisions",
        session.token,
        post({ action: decision, reason: reason.trim() }),
      ),
    onSuccess: () => {
      setReason("");
      onUpdated("Review decision recorded.");
    },
  });
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview.url);
    },
    [preview],
  );

  async function viewDocument() {
    setPreviewError(null);
    try {
      const response = await request(
        "/invoices/" + id + "/document",
        session.token,
      );
      const blob = await response.blob();
      if (!["application/pdf", "image/png", "image/jpeg"].includes(blob.type))
        throw new Error("This document type cannot be previewed.");
      setPreview({ url: URL.createObjectURL(blob), kind: blob.type });
    } catch (error) {
      setPreviewError(
        error instanceof Error
          ? error
          : new Error("Document preview was unavailable."),
      );
    }
  }

  const item = invoice.data;
  const step = stage.indexOf(item?.status ?? "");
  const actions = item?.review?.actions ?? [];
  const selectedAction = actions.includes(action) ? action : actions[0];
  const history = item?.review?.history;
  return (
    <Modal title="Invoice details" onClose={onClose} className="drawer">
      <div className="modal-body">
        {invoice.isPending && <Loading />}
        <ErrorMessage error={invoice.error} />
        {item && (
          <>
            <div className="drawer-title">
              <div>
                <span className="section-kicker">Invoice record</span>
                <h3>
                  {field(item.extracted, "invoice_number") || item.filename}
                </h3>
                <p>
                  {item.filename} · {date(item.created_at)}
                </p>
              </div>
              <Badge value={item.status} />
            </div>
            {step >= 0 ? (
              <ol className="workflow-steps">
                {stage.map((status, index) => (
                  <li key={status} className={index <= step ? "reached" : ""}>
                    <span>
                      {index < step ? <CheckCircle2 size={15} /> : index + 1}
                    </span>
                    {stageLabels[index]}
                  </li>
                ))}
              </ol>
            ) : (
              <div className="drawer-note">
                Current state · {label(item.status)}
              </div>
            )}
            <div className="drawer-section">
              <h4>Source document</h4>
              {["operator", "manager", "compliance", "auditor"].includes(
                session.role,
              ) ? (
                <button
                  className="button secondary"
                  onClick={() => void viewDocument()}
                >
                  <FileStack size={16} /> Preview document
                </button>
              ) : (
                <p className="muted">
                  Source documents require invoice-review permissions.
                </p>
              )}
              <ErrorMessage error={previewError} />
              {preview && (
                <div className="preview">
                  {preview.kind === "application/pdf" ? (
                    <iframe
                      title="Original invoice document"
                      src={preview.url}
                    />
                  ) : (
                    // A locally constructed blob URL cannot use Next.js image optimization.
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={preview.url} alt="Original invoice document" />
                  )}
                  <a
                    className="button ghost"
                    download={item.filename}
                    href={preview.url}
                  >
                    <Download size={16} /> Download original
                  </a>
                </div>
              )}
            </div>
            <div className="drawer-section">
              <h4>Extracted invoice fields</h4>
              <InvoiceFields invoice={item} />
            </div>
            <div className="drawer-section">
              <h4>Validation findings</h4>
              {item.findings.length ? (
                <ul className="evidence-list">
                  {item.findings.map((finding, index) => (
                    <li key={finding.code + index}>
                      <div>
                        <strong>{label(finding.code)}</strong>
                        <p>{finding.message}</p>
                      </div>
                      <Badge value={finding.severity} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No validation findings recorded.</p>
              )}
            </div>
            {item.risk && (
              <div className="drawer-section">
                <h4>Fraud assessment</h4>
                <dl className="field-grid">
                  <div>
                    <dt>Risk category</dt>
                    <dd>
                      <Badge value={item.risk.category} />
                    </dd>
                  </div>
                  <div>
                    <dt>Risk score</dt>
                    <dd>{item.risk.score}</dd>
                  </div>
                  {typeof item.risk.anomaly_score === "number" && (
                    <div>
                      <dt>Anomaly score</dt>
                      <dd>{item.risk.anomaly_score.toFixed(3)}</dd>
                    </div>
                  )}
                </dl>
                {item.risk.indicators?.length > 0 && (
                  <ul className="text-list">
                    {item.risk.indicators.map((indicator, index) => (
                      <li key={index}>{label(indicator)}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
            <div className="drawer-section">
              <h4>Policy citations</h4>
              {item.citations.length ? (
                <ul className="evidence-list">
                  {item.citations.map((cite, index) => (
                    <li key={cite.id + index}>
                      <div>
                        <strong>
                          {cite.title} · {cite.clause}
                        </strong>
                        <p>{cite.text}</p>
                      </div>
                      <span className="quiet-tag">v{cite.version}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No citations recorded for this invoice.</p>
              )}
            </div>
            {(item.route || item.payment_ref) && (
              <div className="drawer-section">
                <h4>Routing and settlement</h4>
                <dl className="field-grid">
                  <div>
                    <dt>Policy route</dt>
                    <dd>{label(item.route)}</dd>
                  </div>
                  <div>
                    <dt>Payment reference</dt>
                    <dd>{item.payment_ref || "—"}</dd>
                  </div>
                </dl>
              </div>
            )}
            {history && history.length > 0 && (
              <section className="drawer-section">
                <h4>Review history</h4>
                <ul className="evidence-list">
                  {history.map((entry) => (
                    <li key={entry.id}>
                      <div>
                        <strong>{decisions[entry.action]}</strong>
                        <p>{entry.reason}</p>
                        <p>
                          {roleLabels[entry.role]} · {date(entry.created_at)}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {selectedAction && (
              <form
                className="drawer-section decision-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (reason.trim().length >= 3) review.mutate(selectedAction);
                }}
              >
                <h4>Record review decision</h4>
                <label htmlFor="review-action">Decision</label>
                <select
                  id="review-action"
                  value={selectedAction}
                  onChange={(event) =>
                    setAction(event.target.value as Decision)
                  }
                >
                  {actions.map((value) => (
                    <option key={value} value={value}>
                      {decisions[value]}
                    </option>
                  ))}
                </select>
                <label htmlFor="review-reason">Reason</label>
                <textarea
                  id="review-reason"
                  minLength={3}
                  maxLength={500}
                  rows={3}
                  required
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
                <ErrorMessage error={review.error} />
                <button
                  className="button primary"
                  disabled={review.isPending || reason.trim().length < 3}
                >
                  <ShieldCheck size={17} />{" "}
                  {review.isPending ? "Recording…" : "Record decision"}
                </button>
              </form>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
