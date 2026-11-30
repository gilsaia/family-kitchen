<script setup lang="ts">
import { onLaunch } from "@dcloudio/uni-app";

declare const wx: any;

onLaunch(() => {
  const transport = import.meta.env.VITE_TRANSPORT || "http";
  const cloudEnv = import.meta.env.VITE_CLOUD_ENV || "";
  if (transport === "cloudrun" && typeof wx !== "undefined" && wx.cloud) {
    try {
      wx.cloud.init({ env: cloudEnv, traceUser: true });
      console.log("[CloudRun] wx.cloud.init ok:", cloudEnv);
    } catch (err) {
      console.error("[CloudRun] wx.cloud.init failed:", err);
    }
  }
  console.log("Family Kitchen launched, transport=", transport);
});
</script>

<style lang="scss">
@import "./styles/theme.scss";
</style>
