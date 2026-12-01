<template>
  <view class="page-wrap">
    <!-- Search Bar + AI Shortcut -->
    <view style="display: flex; gap: 14rpx; align-items: center;">
      <view
        style="flex: 1; display: flex; align-items: center; gap: 12rpx; background: #fff; border: 2rpx solid #efe7dc; border-radius: 22rpx; padding: 14rpx 22rpx;"
      >
        <text style="font-size: 26rpx;">🔍</text>
        <input
          v-model="query"
          placeholder="搜菜名、食材、快手/下饭..."
          confirm-type="search"
          style="flex: 1; font-size: 26rpx;"
          @confirm="loadRecipes"
        />
        <text v-if="query" style="color: #7e7267; padding: 0 8rpx;" @tap="clearSearch">×</text>
      </view>
      <view class="btn-primary" style="padding: 16rpx 24rpx; font-size: 26rpx;" @tap="loadRecipes">搜</view>
    </view>

    <!-- Stage Segmented Pills -->
    <view style="display: flex; gap: 12rpx; align-items: center; justify-content: space-between;">
      <view style="display: flex; gap: 12rpx;">
        <view
          v-for="item in stageTabs"
          :key="item.value"
          style="padding: 10rpx 24rpx; border-radius: 999rpx; font-size: 24rpx; font-weight: 600;"
          :style="stage === item.value ? 'background:#2b241e;color:#fff;' : 'background:#fff;color:#7e7267;border:2rpx solid #efe7dc;'"
          @tap="switchStage(item.value)"
        >
          {{ item.label }}
        </view>
      </view>
      <text style="font-size: 22rpx; color: #7e7267;">共 {{ totalCount }} 道</text>
    </view>

    <!-- Category Scroll Strip -->
    <scroll-view scroll-x style="white-space: nowrap;">
      <view style="display: inline-flex; gap: 12rpx; padding-bottom: 4rpx;">
        <view
          v-for="cat in categoryTabs"
          :key="cat.value"
          style="padding: 8rpx 22rpx; border-radius: 999rpx; font-size: 24rpx; font-weight: 500;"
          :style="category === cat.value ? 'background:#fdeee8;color:#d95d39;font-weight:700;' : 'background:#fff;color:#7e7267;border:2rpx solid #efe7dc;'"
          @tap="switchCategory(cat.value)"
        >
          {{ cat.label }}
        </view>
      </view>
    </scroll-view>

    <!-- Recipe Cards with Optional CDN Cover Image -->
    <view
      v-for="r in recipes"
      :key="r.id"
      class="magazine-card"
      @tap="openDetail(r.id)"
    >
      <image
        v-if="r.cover_url"
        :src="r.cover_url"
        mode="aspectFill"
        lazy-load
        style="width: 100%; height: 240rpx; display: block; background: #faf7f2;"
      />
      <view
        v-else
        style="height: 10rpx;"
        :style="{ background: cardGradient(r.category) }"
      ></view>
      <view style="padding: 26rpx;">
        <view style="display: flex; justify-content: space-between; align-items: center; gap: 12rpx;">
          <text style="font-size: 32rpx; font-weight: 700;">{{ r.title }}</text>
          <text
            :class="r.stage === 'house' ? 'badge-primary' : r.stage === 'candidate' ? 'badge-amber' : 'badge-green'"
            style="flex-shrink: 0;"
          >
            {{ r.stage === "house" ? `我家私房 V${r.version}` : r.stage === "candidate" ? "候选池" : "底库" }}
          </text>
        </view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx;">
          {{ sourceLabel(r.source_type) }} · {{ r.category }} · ⏱ {{ r.prep_minutes }}分钟 · {{ r.difficulty }}
        </view>
        <view v-if="r.tags?.length" style="display: flex; flex-wrap: wrap; gap: 10rpx; margin-top: 16rpx;">
          <text
            v-for="tg in r.tags.slice(0, 4)"
            :key="tg"
            style="background: #faf7f2; color: #7e7267; font-size: 22rpx; padding: 4rpx 14rpx; border-radius: 10rpx;"
          >
            # {{ tg }}
          </text>
        </view>
        <view
          style="margin-top: 22rpx; padding-top: 18rpx; border-top: 2rpx solid #efe7dc; display: flex; justify-content: space-between; align-items: center;"
        >
          <text style="font-size: 24rpx; color: #7e7267;" @tap.stop="promoteRecipe(r)">
            {{ r.stage === "catalog" ? "+ 加入候选池" : r.stage === "candidate" ? "★ 升为私房" : "✓ 私房菜谱" }}
          </text>
          <view class="btn-soft" style="padding: 10rpx 24rpx; font-size: 24rpx;" @tap.stop="openPlanPicker(r)">
            + 加入菜单
          </view>
        </view>
      </view>
    </view>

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
import { kitchenApi, type Recipe } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";
import AddToPlanModal from "@/components/AddToPlanModal.vue";

const userStore = useUserStore();
const query = ref("");
const stage = ref("");
const category = ref("");
const recipes = ref<Recipe[]>([]);
const totalCount = ref(0);
const planModalVisible = ref(false);
const pickingRecipe = ref<{ id: number; title: string }>({ id: 0, title: "" });

const stageTabs = [
  { value: "", label: "全部" },
  { value: "house", label: "我家私房" },
  { value: "candidate", label: "候选池" },
];

const categoryTabs = [
  { value: "", label: "全部分类" },
  { value: "家常炒菜", label: "家常炒菜" },
  { value: "荤菜", label: "荤菜" },
  { value: "素菜", label: "素菜" },
  { value: "汤羹", label: "汤羹" },
  { value: "水产", label: "水产" },
  { value: "蒸菜", label: "蒸菜" },
  { value: "主食", label: "主食" },
];

function sourceLabel(src: string) {
  if (src === "howtocook") return "HowToCook";
  if (src === "cooklikehoc") return "CookLikeHOC";
  if (src === "agent") return "DeepSeek 整理";
  return "手工录入";
}

function cardGradient(cat: string) {
  if (cat.includes("素") || cat.includes("汤")) return "linear-gradient(90deg, #3e8e63, #84b898)";
  if (cat.includes("水产") || cat.includes("蒸")) return "linear-gradient(90deg, #c48319, #e6b566)";
  return "linear-gradient(90deg, #d95d39, #e69d5c)";
}

async function loadRecipes() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  const res = await kitchenApi.listRecipes({
    q: query.value,
    stage: stage.value,
    category: category.value,
    limit: 40,
  });
  recipes.value = res.items;
  totalCount.value = res.total;
}

function clearSearch() {
  query.value = "";
  loadRecipes();
}
function switchStage(val: string) {
  stage.value = val;
  loadRecipes();
}
function switchCategory(val: string) {
  category.value = val;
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

function openPlanPicker(r: Recipe) {
  pickingRecipe.value = { id: r.id, title: r.title };
  planModalVisible.value = true;
}

function openDetail(id: number) {
  uni.navigateTo({ url: `/pages/recipe-detail/index?id=${id}` });
}
</script>
