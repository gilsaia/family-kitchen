<template>
  <view class="page-wrap">
    <!-- Warm Hero Card -->
    <view
      style="background: linear-gradient(135deg, #d95d39, #c48319); color: #fff; border-radius: 32rpx; padding: 32rpx; box-shadow: 0 10rpx 26rpx rgba(217, 93, 57, 0.22);"
    >
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 24rpx; opacity: 0.9;">
            {{ selectedDate === todayStr ? `今天 (${selectedDate})` : selectedDate }} · 我家厨房
          </view>
          <view style="font-size: 38rpx; font-weight: 700; margin-top: 8rpx;">
            {{ selectedDate === todayStr ? `今日已排 ${displayedPlans.length} 道菜` : `当日已排 ${displayedPlans.length} 道菜` }}
          </view>
        </view>
        <view
          style="background: rgba(255,255,255,0.22); padding: 14rpx 26rpx; border-radius: 999rpx; font-size: 26rpx; font-weight: 600;"
          @tap="handleRandomPick"
        >
          🎲 摇一道
        </view>
      </view>
      <view
        style="display: flex; justify-content: space-between; margin-top: 24rpx; font-size: 24rpx; opacity: 0.95;"
      >
        <text>这 7 天共 {{ windowPlans.length }} 道 · 当日约 {{ totalPrepMinutes }} 分钟</text>
        <text style="text-decoration: underline; font-weight: 600;" @tap="generateWindowShopping">
          生成这7天买菜清单 →
        </text>
      </view>
    </view>

    <!-- Segmented Switch & Quick Actions -->
    <view style="display: flex; justify-content: space-between; align-items: center;">
      <view style="display: inline-flex; background: #efe7dc; padding: 6rpx; border-radius: 20rpx; gap: 6rpx;">
        <view
          style="padding: 10rpx 26rpx; border-radius: 16rpx; font-size: 26rpx; font-weight: 600;"
          :style="scope === 'today' ? 'background:#fff;color:#2b241e;box-shadow:0 2rpx 6rpx rgba(0,0,0,0.06);' : 'color:#7e7267;'"
          @tap="selectToday"
        >
          本日菜单
        </view>
        <view
          style="padding: 10rpx 26rpx; border-radius: 16rpx; font-size: 26rpx; font-weight: 600;"
          :style="scope === 'week' ? 'background:#fff;color:#2b241e;box-shadow:0 2rpx 6rpx rgba(0,0,0,0.06);' : 'color:#7e7267;'"
          @tap="scope = 'week'"
        >
          近7天排期
        </view>
      </view>
      <view style="display: flex; gap: 20rpx; align-items: center;">
        <text style="color: #c48319; font-weight: 600; font-size: 26rpx;" @tap="goAi">✨ AI排菜</text>
        <text style="color: #d95d39; font-weight: 600; font-size: 26rpx;" @tap="goRecipes">+ 选菜</text>
      </view>
    </view>

    <!-- Rolling 7-Day Calendar Strip with Prev / Today / Next -->
    <view v-if="scope === 'week'" style="display: flex; flex-direction: column; gap: 12rpx;">
      <view style="display: flex; justify-content: space-between; align-items: center; padding: 0 4rpx;">
        <text style="font-size: 24rpx; color: #7e7267; padding: 6rpx 14rpx; background: #fff; border-radius: 999rpx; border: 2rpx solid #efe7dc;" @tap="shiftWindow(-7)">
          ‹ 前7天
        </text>
        <view style="display: flex; align-items: center; gap: 12rpx;">
          <text style="font-size: 24rpx; font-weight: 600; color: #2b241e;">{{ rangeLabel }}</text>
          <text
            v-if="offsetDays !== 0"
            style="font-size: 22rpx; color: #d95d39; font-weight: 600;"
            @tap="resetToTodayWindow"
          >
            回今天
          </text>
        </view>
        <text style="font-size: 24rpx; color: #d95d39; font-weight: 600; padding: 6rpx 14rpx; background: #fdeee8; border-radius: 999rpx;" @tap="shiftWindow(7)">
          后7天 ›
        </text>
      </view>

      <view style="display: grid; grid-template-columns: repeat(7, 1fr); gap: 8rpx;">
        <view
          v-for="day in windowDays"
          :key="day.dateStr"
          style="padding: 14rpx 4rpx; border-radius: 20rpx; text-align: center; border: 2rpx solid #efe7dc;"
          :style="selectedDate === day.dateStr ? 'background:#d95d39;color:#fff;border-color:#d95d39;' : 'background:#fff;color:#7e7267;'"
          @tap="selectedDate = day.dateStr"
        >
          <view style="font-size: 22rpx;">{{ day.weekday }}</view>
          <view style="font-size: 24rpx; font-weight: 700; margin-top: 6rpx;">
            {{ day.isToday ? "今" : day.label }}
          </view>
          <view
            style="width: 10rpx; height: 10rpx; border-radius: 999rpx; margin: 6rpx auto 0;"
            :style="{
              background: day.count > 0 ? (selectedDate === day.dateStr ? '#fff' : '#d95d39') : 'transparent',
            }"
          ></view>
        </view>
      </view>
    </view>

    <!-- Empty State -->
    <view v-if="displayedPlans.length === 0" class="card" style="text-align: center; padding: 56rpx 32rpx;">
      <view style="font-size: 56rpx; margin-bottom: 10rpx;">🍽️</view>
      <view style="font-size: 30rpx; font-weight: 700;">{{ selectedDate }} 还没排菜</view>
      <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx;">摇一道菜加入这天，或去菜谱库挑选</view>
      <view class="btn-primary" style="margin-top: 28rpx;" @tap="handleRandomPick">🎲 给这天随机选一道</view>
    </view>

    <!-- Dish Cards with Optional Thumbnail, Quick Move & Remove -->
    <view
      v-for="item in displayedPlans"
      :key="item.id"
      class="card"
      @tap="openDetail(item.recipe.id)"
    >
      <view style="display: flex; justify-content: space-between; align-items: flex-start; gap: 16rpx;">
        <image
          v-if="item.recipe.cover_url"
          :src="item.recipe.cover_url"
          mode="aspectFill"
          lazy-load
          style="width: 104rpx; height: 104rpx; border-radius: 18rpx; flex-shrink: 0; background: #faf7f2;"
        />
        <view style="flex: 1; min-width: 0;">
          <view style="display: flex; align-items: center; gap: 12rpx;">
            <view
              style="width: 8rpx; height: 32rpx; border-radius: 999rpx; flex-shrink: 0;"
              :style="{ background: accentColor(item.recipe.category) }"
            ></view>
            <text style="font-size: 32rpx; font-weight: 700;">{{ item.recipe.title }}</text>
            <text v-if="item.recipe.stage === 'house'" class="badge-primary">V{{ item.recipe.version }}</text>
          </view>
          <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx; padding-left: 20rpx;">
            {{ item.recipe.category }} · {{ mealLabel(item.meal_type) }} · ⏱ {{ item.recipe.prep_minutes }}分钟 ·
            {{ freshCount(item.recipe) }}种主配料
          </view>
        </view>
        <view class="btn-soft" style="flex-shrink: 0;" @tap.stop="openCookMode(item.recipe.id)">做这道</view>
      </view>
      <view
        style="margin-top: 20rpx; padding-top: 16rpx; border-top: 2rpx solid #efe7dc; display: flex; justify-content: space-between; align-items: center; gap: 12rpx;"
      >
        <text
          v-if="item.recipe.key_points?.length"
          style="font-size: 24rpx; color: #c48319; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;"
        >
          💡 {{ item.recipe.key_points[0] }}
        </text>
        <text v-else style="font-size: 24rpx; color: #7e7267; flex: 1;">
          点击查看完整用料与步骤
        </text>
        <view style="display: flex; align-items: center; gap: 12rpx; flex-shrink: 0;" @tap.stop>
          <picker mode="date" :value="item.plan_date" @change="(e: any) => movePlanDate(item.id, e)">
            <text
              style="font-size: 22rpx; color: #7e7267; background: #faf7f2; padding: 6rpx 16rpx; border-radius: 999rpx; border: 2rpx solid #efe7dc;"
            >
              换天
            </text>
          </picker>
          <text
            style="font-size: 22rpx; color: #d95d39; background: #fdeee8; padding: 6rpx 16rpx; border-radius: 999rpx; font-weight: 600;"
            @tap.stop="removePlan(item.id)"
          >
            移出
          </text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type MealPlan, type Recipe } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const scope = ref<"today" | "week">("week");
const windowPlans = ref<MealPlan[]>([]);
const offsetDays = ref(0);

function fmtDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function addDays(base: Date, delta: number): Date {
  const d = new Date(base);
  d.setDate(d.getDate() + delta);
  return d;
}

const todayDate = new Date();
const todayStr = fmtDate(todayDate);
const selectedDate = ref(todayStr);

const windowStartDate = computed(() => addDays(todayDate, offsetDays.value));
const windowStartStr = computed(() => fmtDate(windowStartDate.value));
const windowEndStr = computed(() => fmtDate(addDays(windowStartDate.value, 6)));

const rangeLabel = computed(() => {
  const s = windowStartDate.value;
  const e = addDays(s, 6);
  return `${s.getMonth() + 1}/${s.getDate()} ~ ${e.getMonth() + 1}/${e.getDate()}`;
});

const windowDays = computed(() => {
  const weekdayNames = ["日", "一", "二", "三", "四", "五", "六"];
  return Array.from({ length: 7 }, (_, idx) => {
    const d = addDays(windowStartDate.value, idx);
    const ds = fmtDate(d);
    const isMonthStart = d.getDate() === 1;
    return {
      weekday: weekdayNames[d.getDay()],
      label: isMonthStart ? `${d.getMonth() + 1}/1` : String(d.getDate()),
      dateStr: ds,
      isToday: ds === todayStr,
      count: windowPlans.value.filter((p) => p.plan_date === ds).length,
    };
  });
});

const displayedPlans = computed(() =>
  windowPlans.value.filter((p) => p.plan_date === selectedDate.value)
);
const totalPrepMinutes = computed(() =>
  displayedPlans.value.reduce((acc, p) => acc + (p.recipe.prep_minutes || 15), 0)
);

async function loadPlans() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  windowPlans.value = await kitchenApi.listMealPlans(windowStartStr.value, windowEndStr.value);
}

async function shiftWindow(delta: number) {
  offsetDays.value += delta;
  selectedDate.value = windowStartStr.value;
  await loadPlans();
}

async function resetToTodayWindow() {
  offsetDays.value = 0;
  selectedDate.value = todayStr;
  await loadPlans();
}

async function selectToday() {
  scope.value = "today";
  if (offsetDays.value !== 0) {
    offsetDays.value = 0;
    await loadPlans();
  }
  selectedDate.value = todayStr;
}

function accentColor(category: string) {
  if (category.includes("素") || category.includes("汤")) return "#3e8e63";
  if (category.includes("水产") || category.includes("蒸")) return "#c48319";
  return "#d95d39";
}

function freshCount(r: Recipe) {
  return (r.ingredients || []).filter((i) => !i.is_staple).length;
}

function mealLabel(type: string) {
  return type === "lunch" ? "午餐" : type === "breakfast" ? "早餐" : "晚餐";
}

onShow(() => {
  loadPlans();
});

async function handleRandomPick() {
  const picks = await kitchenApi.randomPick({ plan_date: selectedDate.value, count: 1 });
  if (!picks.length) {
    uni.showToast({ title: "暂无可推荐菜谱", icon: "none" });
    return;
  }
  await kitchenApi.addMealPlan({ plan_date: selectedDate.value, meal_type: "dinner", recipe_id: picks[0].id });
  uni.showToast({ title: `已加入：${picks[0].title}`, icon: "success" });
  await loadPlans();
}

async function removePlan(id: number) {
  await kitchenApi.deleteMealPlan(id);
  uni.showToast({ title: "已移出菜单", icon: "none" });
  await loadPlans();
}

async function movePlanDate(id: number, e: any) {
  const newDate = e?.detail?.value;
  if (!newDate) return;
  await kitchenApi.updateMealPlan(id, { plan_date: newDate });
  uni.showToast({ title: `已改期到 ${newDate.slice(5)}`, icon: "success" });
  await loadPlans();
}

async function generateWindowShopping() {
  await kitchenApi.generateShopping({
    start_date: windowStartStr.value,
    end_date: windowEndStr.value,
  });
  uni.showToast({ title: "这7天买菜清单已生成", icon: "success" });
  setTimeout(() => uni.switchTab({ url: "/pages/shopping/index" }), 400);
}

function goRecipes() {
  if (selectedDate.value !== todayStr) {
    uni.setStorageSync("menu_jump_date", selectedDate.value);
  }
  uni.switchTab({ url: "/pages/recipes/index" });
}
function goAi() {
  uni.switchTab({ url: "/pages/ai/index" });
}
function openDetail(id: number) {
  uni.navigateTo({ url: `/pages/recipe-detail/index?id=${id}` });
}
function openCookMode(id: number) {
  uni.navigateTo({ url: `/pages/cook-mode/index?id=${id}` });
}
</script>
