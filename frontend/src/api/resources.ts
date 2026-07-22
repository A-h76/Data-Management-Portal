import { apiFetch } from "./client";

export type ResourceType = "post" | "comment" | "album" | "photo" | "todo" | "user";

export type FieldType = "text" | "textarea" | "number" | "checkbox";

export interface FieldConfig {
  name: string;
  label: string;
  type: FieldType;
}

export interface OwnerContext {
  currentUserId: number;
  isStaff: boolean;
  ownedAlbumIds?: Set<number>;
}

export interface ResourceConfig {
  endpoint: string;
  label: string;
  writable: boolean;
  fields: FieldConfig[];
  title: (item: any) => string;
  subtitle: (item: any) => string;
  ownerOf: (item: any, ctx: OwnerContext) => boolean;
}

function ownsViaUser(item: any, ctx: OwnerContext) {
  return ctx.isStaff || item.user?.id === ctx.currentUserId;
}

export const RESOURCE_CONFIG: Record<ResourceType, ResourceConfig> = {
  post: {
    endpoint: "posts",
    label: "Posts",
    writable: true,
    fields: [
      { name: "title", label: "Title", type: "text" },
      { name: "body", label: "Body", type: "textarea" },
    ],
    title: (item) => item.title,
    subtitle: (item) => `by ${item.user?.username || item.user?.name || "unknown"}`,
    ownerOf: ownsViaUser,
  },
  comment: {
    endpoint: "comments",
    label: "Comments",
    writable: true,
    fields: [
      { name: "post", label: "Post ID", type: "number" },
      { name: "body", label: "Body", type: "textarea" },
    ],
    title: (item) => item.body,
    subtitle: (item) => `on post #${item.post} by ${item.author_name || item.author?.username || "unknown"}`,
    ownerOf: (item, ctx) => ctx.isStaff || item.author?.id === ctx.currentUserId,
  },
  album: {
    endpoint: "albums",
    label: "Albums",
    writable: true,
    fields: [{ name: "title", label: "Title", type: "text" }],
    title: (item) => item.title,
    subtitle: (item) => `by ${item.user?.username || item.user?.name || "unknown"}`,
    ownerOf: ownsViaUser,
  },
  photo: {
    endpoint: "photos",
    label: "Photos",
    writable: true,
    fields: [
      { name: "album", label: "Album ID (must be your own)", type: "number" },
      { name: "title", label: "Title", type: "text" },
      { name: "url", label: "Image URL", type: "text" },
      { name: "thumbnail_url", label: "Thumbnail URL", type: "text" },
    ],
    title: (item) => item.title,
    subtitle: (item) => `in album #${item.album}`,
    ownerOf: (item, ctx) => ctx.isStaff || !!ctx.ownedAlbumIds?.has(item.album),
  },
  todo: {
    endpoint: "todos",
    label: "Todos",
    writable: true,
    fields: [
      { name: "title", label: "Title", type: "text" },
      { name: "completed", label: "Completed", type: "checkbox" },
    ],
    title: (item) => item.title,
    subtitle: (item) => `by ${item.user?.username || item.user?.name || "unknown"}`,
    ownerOf: ownsViaUser,
  },
  user: {
    endpoint: "users",
    label: "Users",
    writable: false,
    fields: [],
    title: (item) => item.name || item.username || `User #${item.id}`,
    subtitle: (item) => `@${item.username || "no-username"}`,
    ownerOf: () => false,
  },
};

export const RESOURCE_TYPES: ResourceType[] = ["post", "comment", "album", "photo", "todo", "user"];

interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export async function listResource(type: ResourceType): Promise<any[]> {
  const data: Paginated<any> = await apiFetch(`/${RESOURCE_CONFIG[type].endpoint}/`);
  return data.results;
}

export async function createResource(type: ResourceType, data: Record<string, unknown>) {
  return apiFetch(`/${RESOURCE_CONFIG[type].endpoint}/`, {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function updateResource(type: ResourceType, id: number, patch: Record<string, unknown>) {
  return apiFetch(`/${RESOURCE_CONFIG[type].endpoint}/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function deleteResource(type: ResourceType, id: number) {
  await apiFetch(`/${RESOURCE_CONFIG[type].endpoint}/${id}/`, { method: "DELETE" });
}
