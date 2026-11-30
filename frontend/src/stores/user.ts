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
        let lastErr: any = null;
        for (let attempt = 0; attempt < 2; attempt++) {
          try {
            this.profile = await kitchenApi.getMe();
            lastErr = null;
            break;
          } catch (err: any) {
            lastErr = err;
            // Retry once automatically in case CloudRun container or Serverless MySQL is cold-starting
            if (attempt === 0 && (err?.statusCode === 0 || err?.statusCode >= 502)) {
              await new Promise((r) => setTimeout(r, 1500));
              continue;
            }
            break;
          }
        }
        if (lastErr) {
          console.error("[ensureAuthenticated] failed:", lastErr);
          uni.showModal({
            title: "连接厨房服务失败",
            content: `${lastErr?.message || "请检查网络或稍后重试"}`,
            confirmText: "重试",
            cancelText: "关闭",
            success: (res) => {
              if (res.confirm) {
                this.ensureAuthenticated();
              }
            },
          });
          return false;
        }
        if (this.profile && this.profile.membership_status !== "approved") {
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
