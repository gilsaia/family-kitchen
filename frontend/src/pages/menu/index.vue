<template>
  <view class="page-wrap">
    <!-- Hero Card -->
    <view
      style="background: linear-gradient(135deg, #d95d39, #c48319); color: #fff; border-radius: 32rpx; padding: 32rpx;"
    >
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 24rpx; opacity: 0.9;">{{ todayStr }} · 我家厨房</view>
          <view style="font-size: 36rpx; font-weight: 700; margin-top: 8rpx;">
            今日已排 {{ todayPlans.length }} 道菜
          </view>
        </view>
        <view
          style="background: rgba(255,255,255,0.22); padding: 14rpx 24rpx; border-radius: 999rpx; font-size: 24rpx; font-weight: 600;"
          @tap="handleRandomPick"
        >
          🎲 摇一道
        </view>
      </view>
      <view
        style="display: flex; justify-content: space-between; margin-top: 24rpx; font-size: 24rpx; opacity: 0.95;"
      >
        <text>本周共 {{ weekPlans.length }} 道安排</text>
        <text style="text-decoration: underline;" @tap="generateWeekShopping">一键生成本周买菜清单 →</text>
      </view>
    </view>

    <!-- Scope Switch -->
    <view style="display: flex; justify-content: space-between; align-items: center;">
      <view style="display: flex; gap: 12rpx;">
        <view
          :class="scope === 'today' ? 'badge-primary' : 'badge-amber'"
          style="padding: 10rpx 24rpx; font-size: 26rpx;"
          @tap="scope = 'today'"
        >
          本日菜单
        </view>
        <view
          :class="scope === 'week' ? 'badge-primary' : 'badge-amber'"
          style="padding: 10rpx 24rpx; font-size: 26rpx;"
          @tap="scope = 'week'"
        >
          本周排期
        </view>
      </view>
      <text style="color: #d95d39; font-weight: 600;" @tap="goRecipes">+ 去选菜</text>
    </view>

    <!-- Plan Cards -->
    <view v-if="displayedPlans.length === 0" class="card" style="text-align: center; padding: 56rpx 32rpx;">
      <view style="font-size: 30rpx; font-weight: 600;">还没想好吃什么？</view>
      <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx;">摇一道菜或从菜谱库挑选加入菜单</view>
      <view class="btn-primary" style="margin-top: 28rpx;" @tap="handleRandomPick">🎲 帮我随机选一道</view>
    </view>

    <view
      v-for="item in displayedPlans"
      :key="item.id"
      class="card"
      @tap="openDetail(item.recipe.id)"
    >
      <view style="display: flex; justify-content: space-between; align-items: flex-start; gap: 16rpx;">
        <view style="flex: 1;">
          <view style="display: flex; align-items: center; gap: 12rpx;">
            <text style="font-size: 32rpx; font-weight: 700;">{{ item.recipe.title }}</text>
            <text v-if="item.recipe.stage === 'house'" class="badge-primary">V{{ item.recipe.version }}</text>
          </view>
          <view style="font-size: 24rpx; color: #7e7267; margin-top: 8rpx;">
            {{ item.plan_date }} · {{ mealLabel(item.meal_type) }} · ⏱ {{ item.recipe.prep_minutes }}分钟
          </view>
        </view>
        <view class="btn-soft" @tap.stop="openCookMode(item.recipe.id)">做这道</view>
      </view>
      <view
        style="margin-top: 20rpx; padding-top: 16rpx; border-top: 2rpx solid #efe7dc; display: flex; justify-content: space-between; align-items: center;"
      >
        <text
          v-if="item.recipe.key_points?.length"
          style="font-size: 24rpx; color: #c48319; flex: 1; padding-right: 16rpx;"
        >
          💡 {{ item.recipe.key_points[0] }}
        </text>
        <text v-else style="font-size: 24rpx; color: #7e7267; flex: 1; padding-right: 16rpx;">
          点击查看完整用料与步骤
        </text>
        <text style="font-size: 24rpx; color: #7e7267;" @tap.stop="removePlan(item.id)">移出</text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type MealPlan } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const scope = ref<"today" | "week">("today");
const weekPlans = ref<MealPlan[]>([]);

function fmtDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const now = new Date();
const todayStr = fmtDate(now);
const monday = new Date(now);
monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
const sunday = new Date(monday);
sunday.setDate(monday.getDate() + 6);
const weekStart = fmtDate(monday);
const weekEnd = fmtDate(sunday);

const todayPlans = computed(() => weekPlans.value.filter((p) => p.plan_date === todayStr));
const displayedPlans = computed(() => (scope.value === "today" ? todayPlans.value : weekPlans.value));

function mealLabel(type: string) {
  return type === "lunch" ? "午餐" : type === "breakfast" ? "早餐" : "晚餐";
}

async function loadPlans() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  weekPlans.value = await kitchenApi.listMealPlans(weekStart, weekEnd);
}

onShow(() => {
  loadPlans();
});

async function handleRandomPick() {
  const picks = await kitchenApi.randomPick({ plan_date: todayStr, count: 1 });
  if (!picks.length) {
    uni.showToast({ title: "暂无可推荐菜谱", icon: "none" });
    return;
  }
  await kitchenApi.addMealPlan({ plan_date: todayStr, meal_type: "dinner", recipe_id: picks[0].id });
  uni.showToast({ title: `已加入：${picks[0].title}`, icon: "success" });
  await loadPlans();
}

async function removePlan(id: number) {
  await kitchenApi.deleteMealPlan(id);
  uni.showToast({ title: "已移出菜单", icon: "none" });
  await loadPlans();
}

async function generateWeekShopping() {
  await kitchenApi.generateShopping({ start_date: weekStart, end_date: weekEnd });
  uni.showToast({ title: "买菜清单已生成", icon: "success" });
  setTimeout(() => uni.switchTab({ url: "/pages/shopping/index" }), 400);
}

function goRecipes() {
  uni.switchTab({ url: "/pages/recipes/index" });
}
function openDetail(id: number) {
  uni.navigateTo({ url: `/pages/recipe-detail/index?id=${id}` });
}
function openCookMode(id: number) {
  uni.navigateTo({ url: `/pages/cook-mode/index?id=${id}` });
}
</script>
