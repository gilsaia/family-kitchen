<template>
  <view class="page-wrap">
    <!-- Status & Quota Header -->
    <view
      style="background: linear-gradient(135deg, #d95d39, #c48319); color: #fff; border-radius: 30rpx; padding: 28rpx 32rpx;"
    >
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 32rpx; font-weight: 700;">✨ DeepSeek 厨房助手</view>
          <view style="font-size: 24rpx; opacity: 0.92; margin-top: 6rpx;">
            {{
              userStore.canUseAi
                ? `白名单已开通 · 本月已用 ${userStore.profile?.monthly_ai_used || 0} / ${userStore.profile?.monthly_ai_quota || 200} 次`
                : "当前账号尚未开通 AI 白名单，请联系家庭管理员开启"
            }}
          </view>
        </view>
        <text
          style="background: rgba(255,255,255,0.22); padding: 8rpx 20rpx; border-radius: 999rpx; font-size: 22rpx; font-weight: 600;"
        >
          Flash
        </text>
      </view>
    </view>

    <view v-if="!userStore.canUseAi" class="card" style="text-align: center; padding: 48rpx 32rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">暂未开通 AI 助手权限</view>
      <view style="font-size: 24rpx; color: #7e7267; margin-top: 12rpx;">
        为控制家庭 API 额度，仅白名单成员可用。请管理员在「家庭」Tab 开启你的 AI 开关。
      </view>
    </view>

    <template v-else>
    <!-- Card 1: Deep Research Named Chef / Dish (Best for Chinese cooking) -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">🔎 名厨 / 菜名深度研究入库</view>
      <view style="font-size: 22rpx; color: #7e7267;">
        输入菜名或博主（如“王刚 回锅肉”），自动联网比对下厨房/知乎做法并输出家庭燃气灶版完整菜谱。
      </view>
      <input
        v-model="researchTopic"
        placeholder="例如：王刚 回锅肉 / 老饭骨 鱼香肉丝 少辣版"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <view class="btn-primary" @tap="submitResearch">深度搜菜并生成菜谱</view>
    </view>

    <!-- Card 2: Fridge Leftover Reverse Planning -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">🧊 清冰箱剩菜反推菜单</view>
      <input
        v-model="fridgeInput"
        placeholder="用逗号分隔剩菜，如：半颗白菜, 五花肉300g, 2个番茄, 粉丝"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <view class="btn-soft" @tap="submitFridgePlan">反推零浪费菜单 + 补买清单</view>
    </view>

    <!-- Card 3: Parse Pasted Recipe Text or Open URL -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">📋 粘贴做法 / 开放链接整理</view>
      <input
        v-model="sourceUrl"
        placeholder="可选：下厨房/知乎等开放链接（公众号建议直接粘贴文字）"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <textarea
        v-model="rawText"
        placeholder="或直接粘贴做法文字、视频字幕、口述要点..."
        style="width: 100%; height: 150rpx; background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx; box-sizing: border-box;"
      />
      <view class="btn-soft" @tap="submitParse">结构化整理菜谱</view>
    </view>

    <!-- Card 4: Tailored Search -->
    <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 30rpx; font-weight: 700;">🔍 按家庭口味定制搜菜</view>
      <input
        v-model="searchQuery"
        placeholder="如：今晚少油、不辣、15分钟快手下饭炒菜"
        style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
      />
      <view class="btn-soft" @tap="submitSearch">本地底库 + 联网定制推荐</view>
    </view>

    <!-- Running Status -->
    <view v-if="polling" class="card" style="text-align: center;">
      <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">⏳ Kitchen Harness 自主执行中...</view>
      <view style="font-size: 24rpx; color: #7e7267; margin-top: 8rpx;">
        正在调用 DeepSeek Flash 联网整理并校验结构完整度（约 5~18 秒）
      </view>
    </view>

    <!-- Result: Parse / Research Recipe Draft -->
    <view
      v-if="activeTask?.status === 'succeeded' && (activeTask.task_type === 'parse_recipe' || activeTask.task_type === 'research_recipe')"
      class="card"
      style="display: flex; flex-direction: column; gap: 16rpx;"
    >
      <view style="font-size: 32rpx; font-weight: 700;">✨ {{ activeTask.result_payload?.title }}</view>
      <view style="font-size: 24rpx; color: #7e7267;">
        {{ activeTask.result_payload?.category }} · ⏱ {{ activeTask.result_payload?.prep_minutes }}分钟 ·
        {{ (activeTask.result_payload?.ingredients || []).length }}种用料 ·
        {{ (activeTask.result_payload?.steps || []).length }}步做法
      </view>
      <view class="keypoint-box" style="font-size: 24rpx;">
        <view v-for="(kp, i) in activeTask.result_payload?.key_points || []" :key="i">💡 {{ kp }}</view>
      </view>
      <view class="btn-primary" style="background: #3e8e63;" @tap="applyDraft">确认收入候选池</view>
    </view>

    <!-- Result: Fridge Leftover Plan -->
    <view
      v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'fridge_plan'"
      class="card"
      style="display: flex; flex-direction: column; gap: 16rpx;"
    >
      <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">
        🧊 {{ activeTask.result_payload?.leftover_summary }}
      </view>
      <view
        v-for="(dish, idx) in activeTask.result_payload?.dishes || []"
        :key="idx"
        style="background: #faf7f2; padding: 18rpx; border-radius: 18rpx;"
      >
        <view style="font-weight: 700;">{{ dish.title }}（⏱ {{ dish.prep_minutes }}分钟）</view>
        <view style="font-size: 22rpx; color: #3e8e63; margin-top: 6rpx;">
          消耗剩菜：{{ (dish.uses_fridge || []).join("、") }}
        </view>
        <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">💡 {{ dish.key_point }}</view>
      </view>
    </view>

    <!-- Result: Search Recommendations -->
    <view
      v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'search_recipes'"
      class="card"
      style="display: flex; flex-direction: column; gap: 14rpx;"
    >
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
    </template>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type AgentTask } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const researchTopic = ref("");
const fridgeInput = ref("");
const sourceUrl = ref("");
const rawText = ref("");
const searchQuery = ref("");
const polling = ref(false);
const activeTask = ref<AgentTask | null>(null);

onShow(() => {
  userStore.ensureAuthenticated();
});

async function pollTask(taskId: string) {
  polling.value = true;
  activeTask.value = null;
  for (let i = 0; i < 45; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    const task = await kitchenApi.getAgentTask(taskId);
    if (task.status === "succeeded" || task.status === "failed") {
      activeTask.value = task;
      polling.value = false;
      if (task.status === "failed") {
        uni.showToast({ title: task.error_message || "任务失败", icon: "none", duration: 3500 });
      }
      return;
    }
  }
  polling.value = false;
  uni.showToast({ title: "任务超时，请稍后刷新", icon: "none" });
}

async function submitResearch() {
  if (!researchTopic.value.trim()) {
    uni.showToast({ title: "请输入想研究的菜名或名厨", icon: "none" });
    return;
  }
  const task = await kitchenApi.researchRecipeTask({ topic: researchTopic.value.trim() });
  await pollTask(task.id);
}

async function submitFridgePlan() {
  const items = fridgeInput.value
    .split(/[,，、\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const task = await kitchenApi.fridgePlanTask({ ingredients: items, include_pantry: true });
  await pollTask(task.id);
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
