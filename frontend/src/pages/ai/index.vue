<template>
  <view class="page-wrap">
    <!-- Status & Quota Header -->
    <view
      style="background: linear-gradient(135deg, #d95d39, #c48319); color: #fff; border-radius: 30rpx; padding: 28rpx 32rpx; box-shadow: 0 10rpx 24rpx rgba(217, 93, 57, 0.2);"
    >
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 34rpx; font-weight: 700;">✨ DeepSeek 厨房助手</view>
          <view style="font-size: 24rpx; opacity: 0.92; margin-top: 8rpx;">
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
          DS Flash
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
      <!-- Running Status -->
      <view v-if="polling" class="card" style="text-align: center; border-color: #d95d39;">
        <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">⏳ Kitchen Harness 自主执行中...</view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 8rpx;">
          正在调用 DeepSeek Flash 联网整理并校验结构完整度（约 5~18 秒）
        </view>
      </view>

      <!-- Active Result Preview (Placed Top When Ready!) -->
      <view
        v-if="activeTask?.status === 'succeeded' && (activeTask.task_type === 'parse_recipe' || activeTask.task_type === 'research_recipe')"
        class="card"
        style="display: flex; flex-direction: column; gap: 16rpx; border: 3rpx solid #d95d39;"
      >
        <view style="display: flex; justify-content: space-between; align-items: center;">
          <text class="badge-primary">✨ 完整菜谱草稿已就绪</text>
          <text style="font-size: 22rpx; color: #7e7267;">⏱ {{ activeTask.result_payload?.prep_minutes }}分钟</text>
        </view>
        <view style="font-size: 34rpx; font-weight: 700;">{{ activeTask.result_payload?.title }}</view>
        <view style="font-size: 24rpx; color: #7e7267;">
          {{ activeTask.result_payload?.category }} ·
          {{ (activeTask.result_payload?.ingredients || []).length }}种用料 ·
          {{ (activeTask.result_payload?.steps || []).length }}步做法
        </view>
        <view class="keypoint-box" style="font-size: 24rpx;">
          <view v-for="(kp, i) in activeTask.result_payload?.key_points || []" :key="i" style="margin-top: 4rpx;">
            💡 {{ kp }}
          </view>
        </view>
        <view class="btn-primary" style="background: #3e8e63;" @tap="applyDraft">✓ 确认收入候选池</view>
      </view>

      <view
        v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'fridge_plan'"
        class="card"
        style="display: flex; flex-direction: column; gap: 16rpx; border: 3rpx solid #3e8e63;"
      >
        <view style="font-size: 28rpx; font-weight: 700; color: #3e8e63;">
          🧊 {{ activeTask.result_payload?.leftover_summary }}
        </view>
        <view
          v-for="(dish, idx) in activeTask.result_payload?.dishes || []"
          :key="idx"
          style="background: #faf7f2; padding: 20rpx; border-radius: 18rpx;"
        >
          <view style="font-weight: 700; font-size: 28rpx;">{{ dish.title }}（⏱ {{ dish.prep_minutes }}分钟）</view>
          <view style="font-size: 22rpx; color: #3e8e63; margin-top: 6rpx;">
            消耗剩菜：{{ (dish.uses_fridge || []).join("、") }}
          </view>
          <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">💡 {{ dish.key_point }}</view>
        </view>
        <view class="btn-primary" style="background: #3e8e63;" @tap="applyFridgePlan">
          ✓ 一键加入今日菜单 & 同步补买清单
        </view>
      </view>

      <view
        v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'search_recipes'"
        class="card"
        style="display: flex; flex-direction: column; gap: 14rpx; border: 3rpx solid #c48319;"
      >
        <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">
          ✨ {{ activeTask.result_payload?.summary }}
        </view>
        <view
          v-for="(rec, idx) in activeTask.result_payload?.recommendations || []"
          :key="idx"
          style="background: #faf7f2; padding: 20rpx; border-radius: 18rpx; display: flex; flex-direction: column; gap: 10rpx;"
        >
          <view style="display: flex; justify-content: space-between; align-items: center;">
            <text style="font-weight: 700; font-size: 28rpx;">{{ rec.title }}</text>
            <text v-if="rec.matched_local_recipe_id" class="badge-green">已在本地库</text>
          </view>
          <view style="font-size: 24rpx; color: #7e7267;">{{ rec.reason }}</view>
          <view style="display: flex; gap: 12rpx; margin-top: 4rpx;">
            <view
              v-if="rec.matched_local_recipe_id"
              class="btn-soft"
              style="flex: 1; padding: 12rpx;"
              @tap="openLocalRecipe(rec.matched_local_recipe_id)"
            >
              查看本地菜谱
            </view>
            <view
              v-if="rec.matched_local_recipe_id"
              class="btn-primary"
              style="flex: 1; padding: 12rpx;"
              @tap="openPlanPicker(rec.matched_local_recipe_id, rec.title)"
            >
              + 加入菜单
            </view>
            <view
              v-else
              class="btn-primary"
              style="flex: 1; padding: 12rpx;"
              @tap="quickResearchFromRec(rec.title)"
            >
              🔎 一键生成完整菜谱并入库
            </view>
          </view>
        </view>
      </view>

      <view
        v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'plan_week'"
        class="card"
        style="display: flex; flex-direction: column; gap: 14rpx; border: 3rpx solid #d95d39;"
      >
        <view style="font-size: 28rpx; font-weight: 700; color: #d95d39;">
          📅 {{ activeTask.result_payload?.planning_notes || "本周菜单规划完成" }}
        </view>
        <view
          v-for="(day, idx) in activeTask.result_payload?.days || []"
          :key="idx"
          style="background: #faf7f2; padding: 18rpx; border-radius: 16rpx; font-size: 24rpx;"
        >
          <text style="font-weight: 700; color: #d95d39;">{{ day.plan_date }}：</text>
          <text>{{ (day.meals || []).flatMap((m: any) => (m.dishes || []).map((d: any) => d.title)).join("、") }}</text>
        </view>
        <view class="btn-primary" style="background: #3e8e63;" @tap="applyWeekPlan">
          ✓ 一键写入近 7 天菜单
        </view>
      </view>

      <view
        v-if="activeTask?.status === 'succeeded' && activeTask.task_type === 'merge_feedback'"
        class="card"
        style="display: flex; flex-direction: column; gap: 14rpx; border: 3rpx solid #c48319;"
      >
        <view style="font-size: 28rpx; font-weight: 700; color: #c48319;">
          📝 实践复盘合并草稿已就绪
        </view>
        <view style="font-size: 26rpx;">{{ activeTask.result_payload?.changes_summary }}</view>
        <view class="btn-primary" style="background: #3e8e63;" @tap="applyFeedbackMerge">
          ✓ 确认升级为我家私房新版
        </view>
      </view>

      <!-- Card 1: Deep Research Named Chef / Dish -->
      <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
        <view style="display: flex; align-items: center; gap: 18rpx;">
          <view
            style="width: 72rpx; height: 72rpx; border-radius: 20rpx; background: #fdeee8; display: flex; align-items: center; justify-content: center; font-size: 34rpx; flex-shrink: 0;"
          >
            🔎
          </view>
          <view>
            <view style="font-size: 30rpx; font-weight: 700;">名厨 / 菜名深度研究入库</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">联网比对下厨房/知乎做法，输出家用燃气灶版</view>
          </view>
        </view>
        <input
          v-model="researchTopic"
          placeholder="例如：王刚 回锅肉 / 老饭骨 鱼香肉丝 少辣版"
          style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
        />
        <view class="btn-primary" @tap="submitResearch">深度搜菜并生成完整菜谱</view>
      </view>

      <!-- Card 2: Fridge Leftover Reverse Planning -->
      <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
        <view style="display: flex; align-items: center; gap: 18rpx;">
          <view
            style="width: 72rpx; height: 72rpx; border-radius: 20rpx; background: #eaf5ee; display: flex; align-items: center; justify-content: center; font-size: 34rpx; flex-shrink: 0;"
          >
            🧊
          </view>
          <view>
            <view style="font-size: 30rpx; font-weight: 700;">清冰箱剩菜反推菜单</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">巧拆剩菜零浪费，只列最小补买清单</view>
          </view>
        </view>
        <input
          v-model="fridgeInput"
          placeholder="用逗号分隔剩菜，如：半颗白菜, 五花肉300g, 2个番茄"
          style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
        />
        <view class="btn-soft" style="background: #eaf5ee; color: #3e8e63;" @tap="submitFridgePlan">
          反推零浪费菜单 + 补买清单
        </view>
      </view>

      <!-- Card 3: Weekly Menu Planner -->
      <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
        <view style="display: flex; align-items: center; gap: 18rpx;">
          <view
            style="width: 72rpx; height: 72rpx; border-radius: 20rpx; background: #fdf5e2; display: flex; align-items: center; justify-content: center; font-size: 34rpx; flex-shrink: 0;"
          >
            📅
          </view>
          <view>
            <view style="font-size: 30rpx; font-weight: 700;">一键统筹本周 5 天晚餐</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">荤素不重样、高食材复用、减少买菜浪费</view>
          </view>
        </view>
        <input
          v-model="weekPref"
          placeholder="家庭偏好（如：2大1小不吃辣，每餐20分钟内）"
          style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
        />
        <view class="btn-soft" style="background: #fdf5e2; color: #c48319;" @tap="submitPlanWeek">
          生成 5 天晚餐规划
        </view>
      </view>

      <!-- Card 4: Parse Pasted Recipe Text or Open URL -->
      <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
        <view style="display: flex; align-items: center; gap: 18rpx;">
          <view
            style="width: 72rpx; height: 72rpx; border-radius: 20rpx; background: #fdeee8; display: flex; align-items: center; justify-content: center; font-size: 34rpx; flex-shrink: 0;"
          >
            📋
          </view>
          <view>
            <view style="font-size: 30rpx; font-weight: 700;">粘贴做法 / 开放链接整理</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">拆解克数、计时与防翻车要点（公众号建议贴正文）</view>
          </view>
        </view>
        <input
          v-model="sourceUrl"
          placeholder="可选：下厨房 / 知乎等开放菜谱链接"
          style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
        />
        <textarea
          v-model="rawText"
          placeholder="或直接粘贴做法文字、视频字幕、口述要点..."
          style="width: 100%; height: 140rpx; background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx; box-sizing: border-box;"
        />
        <view class="btn-soft" @tap="submitParse">结构化整理菜谱</view>
      </view>

      <!-- Card 5: Tailored Search -->
      <view class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
        <view style="display: flex; align-items: center; gap: 18rpx;">
          <view
            style="width: 72rpx; height: 72rpx; border-radius: 20rpx; background: #fdf5e2; display: flex; align-items: center; justify-content: center; font-size: 34rpx; flex-shrink: 0;"
          >
            🔍
          </view>
          <view>
            <view style="font-size: 30rpx; font-weight: 700;">按家庭口味定制搜菜</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">本地 668 道底库 + 联网混合推荐</view>
          </view>
        </view>
        <input
          v-model="searchQuery"
          placeholder="如：今晚少油、不辣、15分钟快手下饭炒菜"
          style="background: #faf7f2; border: 2rpx solid #efe7dc; border-radius: 18rpx; padding: 18rpx;"
        />
        <view class="btn-soft" @tap="submitSearch">本地底库 + 联网推荐</view>
      </view>

      <!-- Recent AI Task History (never lose results when switching tabs) -->
      <view v-if="recentTasks.length" class="card" style="display: flex; flex-direction: column; gap: 14rpx;">
        <view style="font-size: 28rpx; font-weight: 700;">🕘 最近生成记录（点击可回看并导入）</view>
        <view
          v-for="t in recentTasks"
          :key="t.id"
          style="display: flex; justify-content: space-between; align-items: center; padding: 14rpx 16rpx; background: #faf7f2; border-radius: 16rpx;"
          @tap="selectRecentTask(t)"
        >
          <view style="flex: 1; min-width: 0; padding-right: 12rpx;">
            <view style="font-size: 26rpx; font-weight: 600;">{{ taskLabel(t) }}</view>
            <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">{{ taskPreview(t) }}</view>
          </view>
          <text :class="t.status === 'succeeded' ? 'badge-green' : 'badge-amber'">
            {{ t.status === "succeeded" ? "查看/导入" : t.status }}
          </text>
        </view>
      </view>
    </template>

    <AddToPlanModal
      v-model:visible="planModalVisible"
      :recipe-id="pickingRecipe.id"
      :recipe-title="pickingRecipe.title"
    />
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type AgentTask } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";
import AddToPlanModal from "@/components/AddToPlanModal.vue";

const userStore = useUserStore();
const planModalVisible = ref(false);
const pickingRecipe = ref<{ id: number; title: string }>({ id: 0, title: "" });
const researchTopic = ref("");
const fridgeInput = ref("");
const weekPref = ref("");
const sourceUrl = ref("");
const rawText = ref("");
const searchQuery = ref("");
const polling = ref(false);
const activeTask = ref<AgentTask | null>(null);
const recentTasks = ref<AgentTask[]>([]);

async function loadRecent() {
  try {
    recentTasks.value = await kitchenApi.listAgentTasks(6);
  } catch {
    recentTasks.value = [];
  }
}

onShow(async () => {
  const ok = await userStore.ensureAuthenticated();
  if (ok && userStore.canUseAi) {
    await loadRecent();
  }
});

function taskLabel(t: AgentTask) {
  const map: Record<string, string> = {
    research_recipe: "🔎 名厨菜谱研究",
    parse_recipe: "📋 菜谱整理",
    fridge_plan: "🧊 清冰箱菜单",
    plan_week: "📅 本周菜单规划",
    search_recipes: "🔍 定制搜菜",
    merge_feedback: "📝 复盘内化",
  };
  return map[t.task_type] || t.task_type;
}

function taskPreview(t: AgentTask) {
  if (t.status === "failed") return t.error_message || "执行失败";
  const p = t.result_payload || {};
  return p.title || p.summary || p.leftover_summary || p.planning_notes || p.changes_summary || "点击查看结果";
}

function selectRecentTask(t: AgentTask) {
  activeTask.value = t;
  uni.pageScrollTo({ scrollTop: 0, duration: 200 });
}

async function pollTask(taskId: string) {
  polling.value = true;
  activeTask.value = null;
  uni.pageScrollTo({ scrollTop: 0, duration: 200 });
  for (let i = 0; i < 45; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    const task = await kitchenApi.getAgentTask(taskId);
    if (task.status === "succeeded" || task.status === "failed") {
      activeTask.value = task;
      polling.value = false;
      await loadRecent();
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

async function quickResearchFromRec(title: string) {
  researchTopic.value = title;
  const task = await kitchenApi.researchRecipeTask({ topic: title });
  await pollTask(task.id);
}

async function openLocalRecipe(id: number) {
  uni.navigateTo({ url: `/pages/recipe-detail/index?id=${id}` });
}

function openPlanPicker(id: number, title: string) {
  pickingRecipe.value = { id, title };
  planModalVisible.value = true;
}

async function submitFridgePlan() {
  const items = fridgeInput.value
    .split(/[,，、\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const task = await kitchenApi.fridgePlanTask({ ingredients: items, include_pantry: true });
  await pollTask(task.id);
}

async function submitPlanWeek() {
  const d = new Date();
  const start = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const task = await kitchenApi.planWeekTask({
    start_date: start,
    days: 5,
    diners: 3,
    preferences: weekPref.value.trim() || "家常中式炒菜为主，荤素均衡，每餐25分钟内",
  });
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
  const res = await kitchenApi.applyAgentTask(activeTask.value.id, "candidate");
  uni.showToast({ title: "已收入候选池！", icon: "success" });
  activeTask.value = null;
  if (res.recipe_id) {
    setTimeout(() => uni.navigateTo({ url: `/pages/recipe-detail/index?id=${res.recipe_id}` }), 450);
  }
}

async function applyWeekPlan() {
  if (!activeTask.value) return;
  const res = await kitchenApi.applyAgentTask(activeTask.value.id);
  uni.showToast({ title: `已写入 ${res.created_plans || 0} 道排期！`, icon: "success" });
  activeTask.value = null;
  setTimeout(() => uni.switchTab({ url: "/pages/menu/index" }), 500);
}

async function applyFridgePlan() {
  if (!activeTask.value) return;
  const res = await kitchenApi.applyAgentTask(activeTask.value.id);
  uni.showToast({
    title: `已加入 ${res.created_plans || 0} 道菜、${res.created_shopping || 0} 项补买`,
    icon: "success",
  });
  activeTask.value = null;
  setTimeout(() => uni.switchTab({ url: "/pages/menu/index" }), 500);
}

async function applyFeedbackMerge() {
  if (!activeTask.value) return;
  const res = await kitchenApi.applyAgentTask(activeTask.value.id, "house");
  uni.showToast({ title: `已升级为私房 V${res.version}！`, icon: "success" });
  activeTask.value = null;
  if (res.recipe_id) {
    setTimeout(() => uni.navigateTo({ url: `/pages/recipe-detail/index?id=${res.recipe_id}` }), 450);
  }
}
</script>
