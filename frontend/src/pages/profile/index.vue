<template>
  <view class="page-wrap">
    <!-- Current User Status -->
    <view class="card">
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 34rpx; font-weight: 700;">{{ userStore.profile?.nickname }}</view>
          <view style="font-size: 24rpx; color: #7e7267; margin-top: 6rpx;">
            {{ userStore.isAdmin ? "家庭管理员" : "家庭成员" }} · 默认家庭（单家庭模式）
          </view>
        </view>
        <text :class="userStore.canUseAi ? 'badge-green' : 'badge-amber'">
          {{ userStore.canUseAi ? "AI 已授权" : "未开通 AI" }}
        </text>
      </view>
      <view v-if="userStore.canUseAi" style="margin-top: 20rpx; display: flex; justify-content: space-between; align-items: center;">
        <text style="font-size: 24rpx; color: #7e7267;">
          本月 DeepSeek 配额：{{ userStore.profile?.monthly_ai_used }} / {{ userStore.profile?.monthly_ai_quota }}
        </text>
        <view class="btn-soft" style="padding: 10rpx 22rpx;" @tap="openAi">打开 AI 助手</view>
      </view>
    </view>

    <!-- Tester Feedback & Bug Report Board Entry (All Approved Members) -->
    <view
      class="card"
      style="display: flex; justify-content: space-between; align-items: center; gap: 16rpx;"
      @tap="openFeedback"
    >
      <view style="flex: 1;">
        <view style="font-size: 28rpx; font-weight: 700;">💬 吐槽与 Bug 反馈板</view>
        <view style="font-size: 22rpx; color: #7e7267; margin-top: 6rpx;">
          报 Bug、提建议或许愿想吃的菜，大家都能看到进度
        </view>
      </view>
      <view style="display: flex; align-items: center; gap: 10rpx; flex-shrink: 0;">
        <text v-if="feedbackOpenCount > 0" class="badge-primary">{{ feedbackOpenCount }} 待处理</text>
        <text style="font-size: 28rpx; color: #7e7267;">›</text>
      </view>
    </view>

    <!-- Admin BYOK Household DeepSeek Key Config -->
    <view v-if="userStore.isAdmin" class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view style="font-size: 28rpx; font-weight: 700;">🔑 本家庭 DeepSeek 密钥（加密存储）</view>
        <text :class="aiCfg?.has_api_key ? 'badge-green' : 'badge-amber'">
          {{ aiCfg === null ? "读取中..." : aiCfg.has_api_key ? aiCfg.key_hint : "未配置" }}
        </text>
      </view>
      <view style="font-size: 22rpx; color: #7e7267;">
        仅本家庭管理员可写入，服务端加密落库且永不明文回显，普通成员不可见。
      </view>
      <input
        v-model="newApiKey"
        password
        placeholder="输入新的 DeepSeek API Key（sk-...）"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <view class="btn-primary" style="padding: 16rpx;" @tap="saveApiKey">保存并加密密钥</view>
    </view>

    <!-- Admin One-Click In-VPC GitHub Recipe Seeder -->
    <view v-if="userStore.isAdmin" class="card" style="display: flex; flex-direction: column; gap: 14rpx;">
      <view style="font-size: 28rpx; font-weight: 700;">📚 开源菜谱底库同步（内网直拉 GitHub）</view>
      <view style="font-size: 22rpx; color: #7e7267; line-height: 1.5;">
        由云端容器直接拉取 HowToCook 与 CookLikeHOC 菜谱写入内网数据库，无需开启数据库公网访问（幂等，可重复执行）。
      </view>
      <view class="btn-soft" style="padding: 16rpx;" @tap="syncOpenRecipes">
        {{ seeding ? "正在从 GitHub 拉取并导入（约 15~30 秒）..." : "📥 一键同步 668+ 道开源菜谱" }}
      </view>
    </view>

    <!-- Admin Pending Join Requests -->
    <view v-if="userStore.isAdmin" class="card" style="display: flex; flex-direction: column; gap: 18rpx;">
      <view style="font-size: 28rpx; font-weight: 700;">🔔 新成员入家审批（{{ pendingUsers.length }}）</view>
      <view v-if="pendingUsers.length === 0" style="font-size: 24rpx; color: #7e7267;">
        当前没有待审批的新用户申请。
      </view>
      <view
        v-for="u in pendingUsers"
        :key="u.id"
        style="background: #faf7f2; border-radius: 20rpx; padding: 20rpx; display: flex; flex-direction: column; gap: 14rpx;"
      >
        <view style="font-size: 28rpx; font-weight: 600;">{{ u.nickname }}（openid: {{ u.openid.slice(0, 10) }}...）</view>
        <view style="display: flex; gap: 14rpx;">
          <view class="btn-primary" style="flex: 1; padding: 14rpx;" @tap="approve(u.id, false)">仅通过入家</view>
          <view class="btn-soft" style="flex: 1; padding: 14rpx;" @tap="approve(u.id, true)">通过 + 开 AI</view>
          <view style="padding: 14rpx 20rpx; color: #7e7267; font-size: 24rpx;" @tap="reject(u.id)">拒绝</view>
        </view>
      </view>
    </view>

    <!-- Admin Household Members & AI Whitelist -->
    <view v-if="userStore.isAdmin" class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 28rpx; font-weight: 700;">👨‍👩‍👧‍👦 家庭成员与 AI 白名单</view>
      <view
        v-for="m in members"
        :key="m.id"
        style="display: flex; justify-content: space-between; align-items: center; padding: 14rpx 0; border-top: 2rpx solid #efe7dc;"
      >
        <view>
          <view style="font-size: 28rpx; font-weight: 600;">
            {{ m.nickname }}
            <text style="font-size: 22rpx; color: #7e7267;">({{ m.membership_status }})</text>
          </view>
          <view style="font-size: 22rpx; color: #7e7267;">
            AI: {{ m.monthly_ai_used }}/{{ m.monthly_ai_quota }}
          </view>
        </view>
        <view
          v-if="m.membership_status === 'approved' && m.role !== 'admin'"
          :class="m.ai_enabled ? 'badge-green' : 'badge-amber'"
          style="padding: 10rpx 20rpx;"
          @tap="toggleAi(m)"
        >
          {{ m.ai_enabled ? "AI: 开启" : "AI: 关闭" }}
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type UserProfile } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const pendingUsers = ref<UserProfile[]>([]);
const members = ref<UserProfile[]>([]);
const aiCfg = ref<{ has_api_key: boolean; key_hint: string } | null>(null);
const newApiKey = ref("");
const seeding = ref(false);
const feedbackOpenCount = ref(0);

async function loadData() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  try {
    const fb = await kitchenApi.listFeedback();
    feedbackOpenCount.value = fb.open_count;
  } catch {
    feedbackOpenCount.value = 0;
  }
  if (userStore.isAdmin) {
    pendingUsers.value = await kitchenApi.listPendingUsers();
    members.value = await kitchenApi.listUsers();
    aiCfg.value = await kitchenApi.getHouseholdAiConfig();
  }
}

async function saveApiKey() {
  if (!newApiKey.value.trim()) {
    uni.showToast({ title: "请输入 API Key", icon: "none" });
    return;
  }
  aiCfg.value = (await kitchenApi.saveHouseholdAiConfig({ api_key: newApiKey.value.trim() })) as any;
  newApiKey.value = "";
  uni.showToast({ title: "密钥已加密保存", icon: "success" });
}

onShow(() => {
  loadData();
});

async function approve(id: number, aiEnabled: boolean) {
  await kitchenApi.approveUser(id, { ai_enabled: aiEnabled });
  uni.showToast({ title: "已批准加入家庭", icon: "success" });
  await loadData();
}

async function reject(id: number) {
  await kitchenApi.rejectUser(id);
  uni.showToast({ title: "已拒绝该申请", icon: "none" });
  await loadData();
}

async function toggleAi(m: UserProfile) {
  await kitchenApi.adminUpdateUser(m.id, { ai_enabled: !m.ai_enabled });
  uni.showToast({ title: !m.ai_enabled ? "已开启 AI 白名单" : "已关闭 AI 权限", icon: "success" });
  await loadData();
}

function openAi() {
  uni.switchTab({ url: "/pages/ai/index" });
}

function openFeedback() {
  uni.navigateTo({ url: "/pages/feedback/index" });
}

async function syncOpenRecipes() {
  if (seeding.value) return;
  seeding.value = true;
  try {
    await kitchenApi.seedOpenRecipes();
    for (let i = 0; i < 35; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      const st = await kitchenApi.getSeedStatus();
      if (st.status === "succeeded") {
        uni.showToast({
          title: `同步完成：共 ${st.total_catalog} 道菜谱`,
          icon: "success",
          duration: 3000,
        });
        return;
      }
      if (st.status === "failed") {
        uni.showModal({
          title: "同步失败",
          content: st.error || "请稍后重试",
          showCancel: false,
        });
        return;
      }
    }
    uni.showToast({ title: "后台仍在同步中，稍后去菜谱库查看", icon: "none" });
  } catch (e: any) {
    uni.showToast({ title: e.message || "同步失败，请稍后重试", icon: "none", duration: 3000 });
  } finally {
    seeding.value = false;
  }
}
</script>
