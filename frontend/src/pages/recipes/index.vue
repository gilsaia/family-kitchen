<template>
  <view class="page-wrap">
    <!-- Search + AI Button -->
    <view style="display: flex; gap: 16rpx; align-items: center;">
      <input
        v-model="query"
        placeholder="搜菜名、食材、快手/下饭..."
        confirm-type="search"
        style="flex: 1; background: #fff; border: 2rpx solid #efe7dc; border-radius: 22rpx; padding: 18rpx 24rpx; font-size: 26rpx;"
        @confirm="loadRecipes"
      />
      <view v-if="userStore.canUseAi" class="btn-primary" style="padding: 18rpx 26rpx;" @tap="openAi">
        ✨ AI
      </view>
    </view>

    <!-- Stage Filter -->
    <view style="display: flex; gap: 14rpx;">
      <view
        v-for="item in stageTabs"
        :key="item.value"
        :class="stage === item.value ? 'badge-primary' : 'badge-amber'"
        style="padding: 10rpx 24rpx; font-size: 24rpx;"
        @tap="switchStage(item.value)"
      >
        {{ item.label }}
      </view>
    </view>

    <!-- No-Image Magazine Style Cards -->
    <view
      v-for="r in recipes"
      :key="r.id"
      class="magazine-card"
      @tap="openDetail(r.id)"
    >
      <view class="magazine-accent"></view>
      <view style="padding: 26rpx;">
        <view style="display: flex; justify-content: space-between; align-items: center;">
          <text style="font-size: 32rpx; font-weight: 700;">{{ r.title }}</text>
          <text :class="r.stage === 'house' ? 'badge-primary' : 'badge-amber'">
            {{ r.stage === "house" ? `我家私房 V${r.version}` : r.stage === "candidate" ? "候选池" : "底库" }}
          </text>
        </view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx;">
          {{ r.category }} · ⏱ {{ r.prep_minutes }}分钟 · {{ r.difficulty }}
        </view>
        <view
          style="margin-top: 22rpx; padding-top: 18rpx; border-top: 2rpx solid #efe7dc; display: flex; justify-content: space-between; align-items: center;"
        >
          <text style="font-size: 24rpx; color: #7e7267;" @tap.stop="promoteRecipe(r)">
            {{ r.stage === "catalog" ? "+ 加入候选池" : r.stage === "candidate" ? "★ 升为私房" : "✓ 私房菜谱" }}
          </text>
          <view class="btn-soft" style="padding: 10rpx 22rpx; font-size: 24rpx;" @tap.stop="addToday(r.id)">
            + 今日晚餐
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type Recipe } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const query = ref("");
const stage = ref("");
const recipes = ref<Recipe[]>([]);

const stageTabs = [
  { value: "", label: "全部菜谱" },
  { value: "house", label: "我家私房" },
  { value: "candidate", label: "候选池" },
];

async function loadRecipes() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  const res = await kitchenApi.listRecipes({ q: query.value, stage: stage.value, limit: 40 });
  recipes.value = res.items;
}

function switchStage(val: string) {
  stage.value = val;
  loadRecipes();
}

onShow(() => {
  loadRecipes();
});

async function promoteRecipe(r: Recipe) {
  if (r.stage === "house") return;
  const target = r.stage === "catalog" ? "candidate" : "house";
  await kitchenApi.forkRecipe(r.id, target);
  uni.showToast({ title: target === "candidate" ? "已加入候选池" : "已升为私房菜", icon: "success" });
  await loadRecipes();
}

async function addToday(id: number) {
  const d = new Date();
  const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  await kitchenApi.addMealPlan({ plan_date: today, meal_type: "dinner", recipe_id: id });
  uni.showToast({ title: "已加入今日菜单", icon: "success" });
}

function openDetail(id: number) {
  uni.navigateTo({ url: `/pages/recipe-detail/index?id=${id}` });
}
function openAi() {
  uni.navigateTo({ url: "/pages/ai/index" });
}
</script>
