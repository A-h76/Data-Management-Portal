import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import { useToast } from "../components/ToastContext";
import { useConfirm } from "../components/ConfirmDialog";
import { Spinner, SkeletonRows } from "../components/Spinner";
import { Switcher } from "../components/Switcher";
import { apiErrorMessage } from "../api/errors";
import {
  RESOURCE_CONFIG,
  RESOURCE_TYPES,
  listResource,
  createResource,
  updateResource,
  deleteResource,
  type FieldConfig,
  type ResourceType,
} from "../api/resources";

const EMPTY_COPY: Record<ResourceType, string> = {
  post: "No posts yet — create the first one.",
  comment: "No comments yet — be the first to add one.",
  album: "No albums yet — create the first one.",
  photo: "No photos yet — add one to an album you own.",
  todo: "No todos yet — add your first one.",
  user: "No users found.",
};

function renderInput(field: FieldConfig, value: any, onChange: (v: any) => void) {
  if (field.type === "textarea") {
    return <textarea value={value ?? ""} onChange={(e) => onChange(e.target.value)} required />;
  }
  if (field.type === "checkbox") {
    return <input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} />;
  }
  if (field.type === "number") {
    return (
      <input
        type="number"
        className="mono"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        required
      />
    );
  }
  return <input type="text" value={value ?? ""} onChange={(e) => onChange(e.target.value)} required />;
}

export function ResourceBrowserPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const confirm = useConfirm();

  const [activeType, setActiveType] = useState<ResourceType>("todo");
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [ownedAlbumIds, setOwnedAlbumIds] = useState<Set<number>>(new Set());
  const [reloadKey, setReloadKey] = useState(0);

  const [formValues, setFormValues] = useState<Record<string, any>>({});
  const [submitting, setSubmitting] = useState(false);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editValues, setEditValues] = useState<Record<string, any>>({});
  const [savingEdit, setSavingEdit] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const config = RESOURCE_CONFIG[activeType];

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    setEditingId(null);
    setFormValues({});

    (async () => {
      try {
        const list = await listResource(activeType);
        let albumIds = new Set<number>();
        if (activeType === "photo" && user) {
          const albums = await listResource("album");
          albumIds = new Set(albums.filter((a: any) => a.user?.id === user.id).map((a: any) => a.id));
        }
        if (cancelled) return;
        setItems(list);
        setOwnedAlbumIds(albumIds);
      } catch {
        if (!cancelled) {
          setLoadError(`Couldn't load ${RESOURCE_CONFIG[activeType].label.toLowerCase()}. Check your connection and try again.`);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [activeType, user, reloadKey]);

  function buildPayload(fields: FieldConfig[], values: Record<string, any>) {
    const payload: Record<string, unknown> = {};
    for (const field of fields) {
      const raw = values[field.name];
      if (field.type === "number") payload[field.name] = raw === undefined || raw === "" ? undefined : Number(raw);
      else if (field.type === "checkbox") payload[field.name] = !!raw;
      else payload[field.name] = raw ?? "";
    }
    return payload;
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const created = await createResource(activeType, buildPayload(config.fields, formValues));
      setItems((prev) => [created, ...prev]);
      setFormValues({});
      showToast(`${config.label.slice(0, -1)} created.`, "success");
    } catch (err) {
      showToast(apiErrorMessage(err), "error");
    } finally {
      setSubmitting(false);
    }
  }

  function startEdit(item: any) {
    const values: Record<string, any> = {};
    for (const field of config.fields) values[field.name] = item[field.name];
    setEditValues(values);
    setEditingId(item.id);
  }

  async function handleSaveEdit(id: number) {
    setSavingEdit(true);
    try {
      const updated = await updateResource(activeType, id, buildPayload(config.fields, editValues));
      setItems((prev) => prev.map((it) => (it.id === id ? updated : it)));
      setEditingId(null);
      showToast("Saved.", "success");
    } catch (err) {
      showToast(apiErrorMessage(err), "error");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDelete(item: any) {
    const ok = await confirm(`Delete this ${config.label.slice(0, -1).toLowerCase()}? This can't be undone.`);
    if (!ok) return;
    setDeletingId(item.id);
    try {
      await deleteResource(activeType, item.id);
      setItems((prev) => prev.filter((it) => it.id !== item.id));
      showToast(`${config.label.slice(0, -1)} deleted.`, "success");
    } catch (err) {
      showToast(apiErrorMessage(err), "error");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div>
      <h1>Resources</h1>
      <p className="text-muted">Everyone can read; you can only edit or delete what you own.</p>

      <Switcher
        options={RESOURCE_TYPES.map((type) => ({ value: type, label: RESOURCE_CONFIG[type].label }))}
        value={activeType}
        onChange={setActiveType}
      />

      {config.writable && (
        <form className="card" onSubmit={handleCreate} style={{ marginBottom: 24 }}>
          <h3>New {config.label.slice(0, -1)}</h3>
          {config.fields.map((field) => (
            <div className="field" key={field.name}>
              <label>{field.label}</label>
              {renderInput(field, formValues[field.name], (v) =>
                setFormValues((prev) => ({ ...prev, [field.name]: v })),
              )}
            </div>
          ))}
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting && <Spinner />} Add
          </button>
        </form>
      )}

      <div className="card">
        {loading ? (
          <SkeletonRows />
        ) : loadError ? (
          <div className="empty-state">
            <p>{loadError}</p>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ marginTop: 12 }}
              onClick={() => setReloadKey((k) => k + 1)}
            >
              Try again
            </button>
          </div>
        ) : items.length === 0 ? (
          <div className="empty-state">{EMPTY_COPY[activeType]}</div>
        ) : (
          items.map((item) => {
            const canEdit =
              user != null &&
              config.writable &&
              config.ownerOf(item, { currentUserId: user.id, isStaff: user.is_staff, ownedAlbumIds });
            const isEditing = editingId === item.id;

            return (
              <div className="resource-row" key={item.id}>
                {isEditing ? (
                  <div className="resource-row-main" style={{ flexDirection: "column", alignItems: "stretch" }}>
                    {config.fields.map((field) => (
                      <div className="field" key={field.name}>
                        <label>{field.label}</label>
                        {renderInput(field, editValues[field.name], (v) =>
                          setEditValues((prev) => ({ ...prev, [field.name]: v })),
                        )}
                      </div>
                    ))}
                    <div className="resource-row-actions">
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => handleSaveEdit(item.id)}
                        disabled={savingEdit}
                      >
                        {savingEdit && <Spinner />} Save
                      </button>
                      <button type="button" className="btn btn-secondary" onClick={() => setEditingId(null)}>
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="resource-row-main">
                      <span className="id-chip">#{item.id}</span>
                      <div className="resource-row-text">
                        <div className="resource-row-title">{config.title(item)}</div>
                        <div className="text-muted">{config.subtitle(item)}</div>
                      </div>
                      {activeType === "todo" && (
                        <span className={`badge ${item.completed ? "badge-success" : "badge-warning"}`}>
                          {item.completed ? "Done" : "Open"}
                        </span>
                      )}
                      {canEdit && <span className="badge badge-accent">You</span>}
                    </div>
                    {canEdit && (
                      <div className="resource-row-actions">
                        <button type="button" className="btn btn-secondary" onClick={() => startEdit(item)}>
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger"
                          onClick={() => handleDelete(item)}
                          disabled={deletingId === item.id}
                        >
                          {deletingId === item.id ? <Spinner /> : "Delete"}
                        </button>
                      </div>
                    )}
                  </>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
