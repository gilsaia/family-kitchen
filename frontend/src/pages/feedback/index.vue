<template>
  <view class="page-wrap">
    <!-- Compose New Feedback -->
    <view class="card" style="display: flex; flex-direction: column; gap: 18rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">💬 留个言 / 报个 Bug</view>
      <view style="font-size: 22rpx; color: #7e7267;">
        用着哪里别扭、发现了 Bug，或者想许愿加什么菜/功能，直接写在这里！
      </view>

      <!-- Category Pills -->
      <view style="display: flex; gap: 12rpx;">
        <view
          v-for="cat in categoryOptions"
          :key="cat.value"
          style="flex: 1; text-align: center; padding: 14rpx 8rpx; border-radius: 18rpx; font-size: 24rpx; font-weight: 600; border: 2rpx solid #efe7dc;"
          :style="category === cat.value ? 'background:#fdeee8;color:#d95d39;border-color:#d95d39;' : 'background:#faf7f2;color:#7e7267;'"
          @tap="category = cat.value"
        >
          {{ cat.label }}
        </view>
      </view>

      <!-- Page Hint Pills -->
      <view style="display: flex; flex-wrap: wrap; gap: 10rpx;">
        <view
          v-for="pg in pageOptions"
          :key="pg"
          style="padding: 8rpx 18rpx; border-radius: 999rpx; font-size: 22rpx;"
          :style="pageHint === pg ? 'background:#2b241e;color:#fff;' : 'background:#faf7f2;color:#7e7267;border:2rpx solid #efe7dc;'"
          @tap="pageHint = pageHint === pg ? '' : pg"
        >
          {{ pg }}
        </view>
      </view>

      <textarea
        v-model="content"
        placeholder="例如：在菜谱页点加入菜单时希望可以选明天午餐..."
        maxlength="1000"
        style="width: 100%; height: 170rpx; background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx; font-size: 26rpx; box-sizing: border-box;"
      />

      <view class="btn-primary" style="padding: 18rpx;" @tap="submitFeedback">
        {{ submitting ? "提交中..." : "发布到留言板" }}
      </view>
    </view>

    <!-- Feedback List -->
    <view style="display: flex; justify-content: space-between; align-items: center; padding: 0 8rpx;">
      <text style="font-size: 28rpx; font-weight: 700;">📋 全部留言（{{ items.length }}）</text>
      <text style="font-size: 24rpx; color: #d95d39; font-weight: 600;">{{ openCount }} 条待处理</text>
    </view>

    <view v-if="items.length === 0" class="card" style="text-align: center; padding: 48rpx 28rpx; color: #7e7267;">
      还没有留言，来做第一个吐槽或提建议的人吧！
    </view>

    <view
      v-for="item in items"
      :key="item.id"
      class="card"
      style="display: flex; flex-direction: column; gap: 14rpx;"
      :style="item.status === 'done' ? 'opacity: 0.78;' : ''"
    >
      <view style="display: flex; justify-content: space-between; align-items: center; gap: 10rpx;">
        <view style="display: flex; align-items: center; gap: 10rpx; flex-wrap: wrap;">
          <text :class="categoryBadgeClass(item.category)">{{ categoryLabel(item.category) }}</text>
          <text
            v-if="item.page_hint"
            style="font-size: 20rpx; background: #faf7f2; color: #7e7267; padding: 4rpx 12rpx; border-radius: 999rpx;"
          >
            {{ item.page_hint }}
          </text>
        </view>
        <text :class="item.status === 'done' ? 'badge-green' : 'badge-amber'">
          {{ item.status === "done" ? "✓ 已解决" : item.status === "wontfix" ? "暂不做" : "待处理" }}
        </text>
      </view>

      <view style="font-size: 28rpx; color: #2b241e; line-height: 1.55; white-space: pre-wrap;">
        {{ item.content }}
      </view>

      <view
        v-if="item.admin_reply"
        style="background: #eaf5ee; border-left: 6rpx solid #3e8e63; padding: 14rpx 18rpx; border-radius: 12rpx; font-size: 24rpx; color: #2b241e;"
      >
        <text style="font-weight: 700; color: #3e8e63;">管理员回复：</text>{{ item.admin_reply }}
      </view>

      <view
        style="display: flex; justify-content: space-between; align-items: center; padding-top: 12rpx; border-top: 2rpx solid #efe7dc; font-size: 22rpx; color: #7e7267;"
      >
        <text>{{ item.author_nickname }} · {{ formatTime(item.created_at) }}</text>
        <view style="display: flex; gap: 18rpx; align-items: center;">
          <text
            v-if="userStore.isAdmin"
            style="color: #d95d39; font-weight: 600;"
            @tap="openReply(item)"
          >
            回复
          </text>
          <text
            v-if="userStore.isAdmin"
            style="color: #3e8e63; font-weight: 600;"
            @tap="toggleResolve(item)"
          >
            {{ item.status === "done" ? "重开" : "标为已解决" }}
          </text>
          <text
            v-if="userStore.isAdmin || item.user_id === userStore.profile?.id"
            style="color: #9b8f84;"
            @tap="removeFeedback(item.id)"
          >
            删除
          </text>
        </view>
      </view>
    </view>

    <!-- Admin Reply Modal -->
    <view
      v-if="replyingItem"
      style="position: fixed; left: 0; right: 0; top: 0; bottom: 0; background: rgba(43, 36, 30, 0.48); z-index: 999; display: flex; flex-direction: column; justify-content: flex-end;"
      @tap="replyingItem = null"
    >
      <view
        style="background: #fff; border-radius: 32rpx 32rpx 0 0; padding: 32rpx 28rpx 44rpx; display: flex; flex-direction: column; gap: 18rpx;"
        @tap.stop
      >
        <view style="font-size: 30rpx; font-weight: 700;">回复 {{ replyingItem.author_nickname }} 的留言</view>
        <textarea
          v-model="replyText"
          placeholder="例如：已收到，1.0.4 已修复！"
          style="width: 100%; height: 150rpx; background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 16rpx; font-size: 26rpx; box-sizing: border-box;"
        />
        <view style="display: flex; gap: 14rpx;">
          <view class="btn-soft" style="flex: 1; padding: 18rpx;" @tap="saveReply(false)">仅回复</view>
          <view class="btn-primary" style="flex: 1; padding: 18rpx; background: #3e8e63;" @tap="saveReply(true)">
            回复并标为已解决
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type FeedbackMessage } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const category = ref<"bug" | "idea" | "recipe">("bug");
const pageHint = ref("");
const content = ref("");
const submitting = ref(false);
const items = ref<FeedbackMessage[]>([]);
const openCount = ref(0);

const replyingItem = ref<FeedbackMessage | null>(null);
const replyText = ref("");

const categoryOptions = [
  { value: "bug" as const, label: "🐛 报 Bug" },
  { value: "idea" as const, label: "💡 提建议" },
  { value: "recipe" as const, label: "🍲 许愿加菜" },
];
const pageOptions = ["菜单", "菜谱", "AI助手", "买菜", "烹饪模式", "其他"];

function categoryLabel(cat: string) {
  if (cat === "bug") return "🐛 Bug";
  if (cat === "recipe") return "🍲 许愿加菜";
  return "💡 建议";
}

function categoryBadgeClass(cat: string) {
  if (cat === "bug") return "badge-primary";
  if (cat === "recipe") return "badge-green";
  return "badge-amber";
}

function formatTime(iso: string) {
  if (!iso) return "";
  return iso.slice(5, 16).replace("T", " ");
}

async function loadFeedback() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  const res = await kitchenApi.listFeedback();
  items.value = res.items;
  openCount.value = res.open_count;
}

onShow(() => {
  loadFeedback();
});

async function submitFeedback() {
  const text = content.value.trim();
  if (text.length < 2) {
    uni.showToast({ title: "请至少写 2 个字哦", icon: "none" });
    return;
  }
  if (submitting.value) return;
  submitting.value = true;
  try {
    await kitchenApi.createFeedback({
      category: category.value,
      page_hint: pageHint.value,
      content: text,
    });
    content.value = "";
    pageHint.value = "";
    uni.showToast({ title: "已提交，感谢反馈！", icon: "success" });
    await loadFeedback();
  } catch (e: any) {
    uni.showToast({ title: e?.message || "提交失败", icon: "none" });
  } finally {
    submitting.value = false;
  }
}

function openReply(item: FeedbackMessage) {
  replyingItem.value = item;
  replyText.value = item.admin_reply || "";
}

async function saveReply(markDone: boolean) {
  if (!replyingItem.value) return;
  await kitchenApi.updateFeedback(replyingItem.value.id, {
    admin_reply: replyText.value.trim(),
    status: markDone ? "done" : replyingItem.value.status,
  });
  replyingItem.value = null;
  uni.showToast({ title: markDone ? "已回复并解决" : "已保存回复", icon: "success" });
  await loadFeedback();
}

async function toggleResolve(item: FeedbackMessage) {
  const next = item.status === "done" ? "open" : "done";
  await kitchenApi.updateFeedback(item.id, { status: next });
  uni.showToast({ title: next === "done" ? "已标为解决" : "已重新打开", icon: "success" });
  await loadFeedback();
}

async function removeFeedback(id: number) {
  await kitchenApi.deleteFeedback(id);
  uni.showToast({ title: "已删除留言", icon: "none" });
  await loadFeedback();
}
</script>
