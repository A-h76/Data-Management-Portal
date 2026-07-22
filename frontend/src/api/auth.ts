import { apiFetch, clearTokens, setTokens } from "./client";

export interface CurrentUser {
  id: number;
  email: string;
  name: string;
  username: string;
  phone: string;
  website: string;
  address: unknown;
  company: unknown;
  date_joined: string;
  is_staff: boolean;
}

export async function login(email: string, password: string) {
  const data = await apiFetch("/auth/login/", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setTokens(data.access, data.refresh);
}

export async function register(email: string, password: string, name?: string) {
  const data = await apiFetch("/auth/register/", {
    method: "POST",
    body: JSON.stringify({ email, password, name }),
  });
  setTokens(data.access, data.refresh);
}

export function logout() {
  clearTokens();
}

export async function fetchMe(): Promise<CurrentUser> {
  return apiFetch("/auth/me/");
}

export async function updateMe(patch: Partial<Pick<CurrentUser, "name" | "username" | "phone" | "website">>): Promise<CurrentUser> {
  return apiFetch("/auth/me/", {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function requestPasswordReset(email: string): Promise<void> {
  await apiFetch("/auth/password-reset/", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function confirmPasswordReset(
  uid: string,
  token: string,
  newPassword1: string,
  newPassword2: string,
): Promise<void> {
  await apiFetch("/auth/password-reset/confirm/", {
    method: "POST",
    body: JSON.stringify({ uid, token, new_password1: newPassword1, new_password2: newPassword2 }),
  });
}
