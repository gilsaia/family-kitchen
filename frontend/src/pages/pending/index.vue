<template>
  <view class="page-wrap">
    <view class="card" style="text-align: center; padding: 56rpx 36rpx;">
      <view style="font-size: 72rpx; margin-bottom: 16rpx;">🍲</view>
      <view style="font-size: 36rpx; font-weight: 700;">
        {{ status === "rejected" ? "入家申请未通过" : "等待家庭管理员审批" }}
      </view>
      <view style="font-size: 26rpx; color: #7e7267; margin-top: 16rpx; line-height: 1.6;">
        {{
          status === "rejected"
            ? "当前账号暂无权访问我家厨房，如有疑问请联系管理员重新审批。"
            : "为保护家庭菜谱与 AI 额度，新成员首次进入需由管理员确认通过。"
        }}
      </view>
    </view>

    <view v-if="status === 'pending'" class="card" style="display: flex; flex-direction: column; gap: 20rpx;">
      <view style="font-size: 26rpx; font-weight: 600;">先填一下称呼，方便管理员认出你</view>
      <input
        v-model="nickname"
        placeholder="例如：妈妈、爸爸、小杨..."
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 20rpx;"
      />
      <view class="btn-soft" @tap="saveNickname">保存称呼</view>
    </view>

    <view class="btn-primary" @tap="checkApproval">刷新审批状态</view>

    <view
      v-if="userStore.profile?.openid"
      class="card"
      style="margin-top: 24rpx; display: flex; flex-direction: column; gap: 12rpx;"
    >
      <view style="font-size: 24rpx; color: #7e7267;">
        微信身份标识（首次部署配置管理员 ADMIN_OPENIDS 时使用）
      </view>
      <view
        style="font-size: 24rpx; font-family: monospace; background: #faf7f2; padding: 16rpx; border-radius: 14rpx; word-break: break-all; color: #3d352e;"
      >
        {{ userStore.profile.openid }}
      </view>
      <view class="btn-soft" style="font-size: 24rpx; padding: 14rpx 20rpx;" @tap="copyOpenId">
        复制我的 OpenID
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const nickname = ref("");
const status = computed(() => userStore.profile?.membership_status || "pending");

onShow(async () => {
  try {
    const me = await kitchenApi.getMe();
    userStore.profile = me;
    nickname.value = me.nickname === "待审批新成员" ? "" : me.nickname;
    if (me.membership_status === "approved") {
      uni.switchTab({ url: "/pages/menu/index" });
    }
  } catch (e: any) {
    uni.showToast({ title: e.message || "加载失败", icon: "none" });
  }
});

async function saveNickname() {
  if (!nickname.value.trim()) return;
  const updated = await kitchenApi.updateMe({ nickname: nickname.value.trim() });
  userStore.profile = updated;
  uni.showToast({ title: "已更新称呼", icon: "success" });
}

async function checkApproval() {
  const me = await kitchenApi.getMe();
  userStore.profile = me;
  if (me.membership_status === "approved") {
    uni.showToast({ title: "审批已通过！", icon: "success" });
    setTimeout(() => uni.switchTab({ url: "/pages/menu/index" }), 500);
  } else {
    uni.showToast({ title: "暂未通过，请稍后再试", icon: "none" });
  }
}

function copyOpenId() {
  const openid = userStore.profile?.openid;
  if (!openid) return;
  uni.setClipboardData({
    data: openid,
    success: () => uni.showToast({ title: "已复制 OpenID", icon: "success" }),
  });
}
</script>
