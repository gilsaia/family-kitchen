<template>
  <view class="page-wrap">
    <!-- Card 1: Parse Recipe from Text or URL -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">📋 粘贴做法 / 链接一键结构化</view>
      <input
        v-model="sourceUrl"
        placeholder="可选：粘贴菜谱或视频文章链接（DeepSeek 原生读取）"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <textarea
        v-model="rawText"
        placeholder="或直接粘贴做法文字、视频字幕、口述要点..."
        style="width: 100%; height: 180rpx; background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx; box-sizing: border-box;"
      />
      <view class="btn-primary" @tap="submitParse">交给 DeepSeek 整理</view>
    </view>

    <!-- Card 2: Tailored Search (Local + DeepSeek Native Web Search) -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">🔍 按家庭口味定制搜菜</view>
      <input
        v-model="searchQuery"
        placeholder="如：今晚少油、不辣、15分钟快手下饭炒菜"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <view class="btn-soft" @tap="submitSearch">联网 + 本地库定制推荐</view>
    </view>

    <!-- Running / Result Preview -->
    <view v-if="polling" class="card" style="text-align: center;">
      <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">⏳ DeepSeek 异步整理中...</view>
      <view style="font-size: 24rpx; color: #7e7267; margin-top: 8rpx;">正在结构化拆解食材克数与火候关键点</view>
    </view>

    <view v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'parse_recipe'" class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 32rpx; font-weight: 700;">✨ {{ activeTask.result_payload?.title }}</view>
      <view class="keypoint-box" style="font-size: 24rpx;">
        <view v-for="(kp, i) in activeTask.result_payload?.key_points || []" :key="i">💡 {{ kp }}</view>
      </view>
      <view class="btn-primary" style="background: #3e8e63;" @tap="applyDraft">确认收入候选池</view>
    </view>

    <view v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'search_recipes'" class="card" style="display: flex; flex-direction: column; gap: 14rpx;">
      <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">
        ✨ {{ activeTask.result_payload?.summary }}
      </view>
      <view
        v-for="(rec, idx) in activeTask.result_payload?.recommendations || []"
        :key="idx"
        style="background: #faf7f2; padding: 18rpx; border-radius: 18rpx;"
      >
        <view style="font-weight: 700;">{{ rec.title }}</view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 6rpx;">{{ rec.reason }}</view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { kitchenApi, type AgentTask } from "@/api/kitchen";

const sourceUrl = ref("");
const rawText = ref("");
const searchQuery = ref("");
const polling = ref(false);
const activeTask = ref<AgentTask | null>(null);

async function pollTask(taskId: string) {
  polling.value = true;
  activeTask.value = null;
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    const task = await kitchenApi.getAgentTask(taskId);
    if (task.status === "succeeded" || task.status === "failed") {
      activeTask.value = task;
      polling.value = false;
      if (task.status === "failed") {
        uni.showToast({ title: task.error_message || "任务失败", icon: "none" });
      }
      return;
    }
  }
  polling.value = false;
  uni.showToast({ title: "任务超时，请稍后刷新", icon: "none" });
}

async function submitParse() {
  if (!rawText.value.trim() && !sourceUrl.value.trim()) {
    uni.showToast({ title: "请先输入做法或链接", icon: "none" });
    return;
  }
  const task = await kitchenApi.parseRecipeTask({
    raw_text: rawText.value.trim(),
    source_url: sourceUrl.value.trim() || undefined,
  });
  await pollTask(task.id);
}

async function submitSearch() {
  if (!searchQuery.value.trim()) return;
  const task = await kitchenApi.searchRecipesTask({
    query: searchQuery.value.trim(),
    use_web_search: true,
  });
  await pollTask(task.id);
}

async function applyDraft() {
  if (!activeTask.value) return;
  await kitchenApi.applyAgentTask(activeTask.value.id, "candidate");
  uni.showToast({ title: "已收入候选池！", icon: "success" });
  activeTask.value = null;
}
</script>
