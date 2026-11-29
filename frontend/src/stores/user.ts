import { defineStore } from "pinia";
import { kitchenApi, type UserProfile } from "@/api/kitchen";

export const useUserStore = defineStore("user", {
  state: () => ({
    profile: null as UserProfile | null,
    loading: false,
  }),
  getters: {
    isApproved: (state) => state.profile?.membership_status === "approved",
    isAdmin: (state) =>
      state.profile?.membership_status === "approved" &&
      (state.profile?.role === "owner" || state.profile?.role === "admin"),
    canUseAi: (state) =>
      state.profile?.membership_status === "approved" && Boolean(state.profile?.ai_enabled),
  },
  actions: {
    async ensureAuthenticated(): Promise<boolean> {
      this.loading = true;
      try {
        this.profile = await kitchenApi.getMe();
        if (this.profile.membership_status !== "approved") {
          uni.reLaunch({ url: "/pages/pending/index" });
          return false;
        }
        return true;
      } finally {
        this.loading = false;
      }
    },
  },
});
