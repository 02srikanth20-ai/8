import { request, token } from "./client.js";

const authenticate = async (path, body) => {
  const data = await request(path, { method: "POST", body });
  token.set(data.access_token);
  return data;
};

export const api = {
  health: () => request("/health"),

  register: (body) => authenticate("/auth/register", body),
  login: (body) => authenticate("/auth/login", body),
  logout: async () => {
    try {
      await request("/auth/logout", { method: "POST" });
    } finally {
      token.clear();
    }
  },

  getMe: () => request("/users/me"),
  updateMe: (body) => request("/users/me", { method: "PATCH", body }),
  deleteMe: async () => {
    await request("/users/me", { method: "DELETE" });
    token.clear();
  },

  updateLocation: ({ latitude, longitude }) =>
    request("/users/me/location", { method: "PUT", body: { latitude, longitude } }),
  deleteLocation: () => request("/users/me/location", { method: "DELETE" }),
  setSharing: (enabled) => request("/users/me/sharing", { method: "PATCH", body: { enabled } }),

  getUsers: ({ q, college, minAge, maxAge, maxKm, limit } = {}) =>
    request("/users", {
      params: { q, college, min_age: minAge, max_age: maxAge, max_km: maxKm, limit },
    }),
  getUser: (id) => request(`/users/${encodeURIComponent(id)}`),
  getDashboard: () => request("/dashboard"),
};
