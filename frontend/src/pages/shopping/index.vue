<template>
  <view class="page-wrap">
    <!-- Summary & Sync Actions -->
    <view class="card" style="display: flex; flex-direction: column; gap: 20rpx;">
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view>
          <view style="font-size: 32rpx; font-weight: 700;">本周买菜清单</view>
          <view style="font-size: 24rpx; color: #7e7267; margin-top: 6rpx;">
            待买生鲜 <text style="color: #d95d39; font-weight: 700;">{{ shopping?.fresh_remaining || 0 }}</text> 项 · 家人勾选同步
          </view>
        </view>
        <text class="badge-green">{{ shopping?.week_key || "本周" }}</text>
      </view>

      <view style="display: flex; gap: 14rpx;">
        <view
          class="btn-primary"
          style="flex: 1; padding: 16rpx 20rpx; font-size: 26rpx;"
          @tap="syncFromWeekMenu"
        >
          {{ syncing ? "同步中..." : "🔄 从本周菜单同步" }}
        </view>
        <view
          class="btn-soft"
          style="padding: 16rpx 22rpx; font-size: 26rpx;"
          @tap="syncFromTodayMenu"
        >
          📅 仅同步今日
        </view>
      </view>
    </view>

    <!-- Manual Quick Add -->
    <view style="display: flex; gap: 14rpx;">
      <input
        v-model="quickName"
        placeholder="顺手加一项（如：鲜牛奶、香菜）"
        confirm-type="done"
        style="flex: 1; background: #fff; border: 2rpx solid #efe7dc; border-radius: 20rpx; padding: 18rpx 22rpx; font-size: 26rpx;"
        @confirm="handleQuickAdd"
      />
      <view class="btn-primary" style="padding: 18rpx 28rpx;" @tap="handleQuickAdd">+ 加购</view>
    </view>

    <!-- Empty State -->
    <view
      v-if="isEmpty"
      class="card"
      style="text-align: center; padding: 56rpx 32rpx; display: flex; flex-direction: column; gap: 18rpx;"
    >
      <view style="font-size: 56rpx;">🛒</view>
      <view style="font-size: 30rpx; font-weight: 700;">买菜清单还是空的</view>
      <view style="font-size: 24rpx; color: #7e7267;">
        先在「菜单」页选好本日或本周菜谱，再点下方按钮一键汇总合并食材。
      </view>
      <view class="btn-primary" style="margin-top: 8rpx;" @tap="syncFromWeekMenu">
        🔄 从本周菜单一键生成清单
      </view>
    </view>

    <!-- Fresh Groups -->
    <view
      v-for="(items, cat) in shopping?.fresh_groups || {}"
      :key="cat"
      class="card"
      style="display: flex; flex-direction: column; gap: 12rpx;"
    >
      <view style="font-size: 24rpx; font-weight: 700; color: #7e7267;">{{ cat }}</view>
      <view
        v-for="item in items"
        :key="item.id"
        style="display: flex; justify-content: space-between; align-items: center; padding: 14rpx 12rpx; border-radius: 18rpx; gap: 16rpx;"
        :style="{ background: item.checked ? '#faf7f2' : 'transparent' }"
        @tap="toggleItem(item)"
      >
        <!-- Crisp Circular Checkbox -->
        <view
          style="width: 40rpx; height: 40rpx; border-radius: 999rpx; display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: 24rpx; font-weight: 700;"
          :style="item.checked ? 'background:#3e8e63;color:#fff;border:2rpx solid #3e8e63;' : 'background:#fff;border:3rpx solid #c4b8aa;'"
        >
          {{ item.checked ? "✓" : "" }}
        </view>
        <view style="flex: 1; min-width: 0;">
          <view
            style="font-size: 28rpx; font-weight: 600;"
            :style="{ textDecoration: item.checked ? 'line-through' : 'none', opacity: item.checked ? 0.5 : 1 }"
          >
            {{ item.ingredient_name }}
          </view>
          <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">
            {{ item.source_recipes.join("、") }}
          </view>
        </view>
        <text
          style="font-size: 26rpx; font-weight: 600; color: #d95d39; flex-shrink: 0;"
          :style="{ opacity: item.checked ? 0.4 : 1 }"
        >
          {{ item.amount_display }}
        </text>
        <text
          style="font-size: 22rpx; color: #7e7267; padding: 8rpx 12rpx; border-radius: 10rpx; background: #faf7f2; flex-shrink: 0;"
          @tap.stop="removeItem(item.id)"
        >
          删
        </text>
      </view>
    </view>

    <!-- Collapsible Staples -->
    <view v-if="shopping?.staples?.length" class="card">
      <view
        style="display: flex; justify-content: space-between; font-size: 26rpx; font-weight: 600; color: #7e7267;"
        @tap="showStaples = !showStaples"
      >
        <text>🧂 厨房常备调料（核对余量 · {{ shopping.staples.length }} 项）</text>
        <text>{{ showStaples ? "收起 ▲" : "展开 ▼" }}</text>
      </view>
      <view v-if="showStaples" style="margin-top: 20rpx; display: flex; flex-direction: column; gap: 12rpx;">
        <view
          v-for="s in shopping.staples"
          :key="s.id"
          style="display: flex; justify-content: space-between; align-items: center; padding: 10rpx 0; border-top: 2rpx solid #efe7dc;"
          @tap="toggleItem(s)"
        >
          <text :style="{ opacity: s.checked ? 0.5 : 1, textDecoration: s.checked ? 'line-through' : 'none' }">
            {{ s.checked ? "✓ " : "○ " }}{{ s.ingredient_name }}
          </text>
          <text style="font-size: 22rpx; color: #7e7267;">{{ s.source_recipes.join("、") }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type ShoppingItem, type ShoppingListGrouped } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const shopping = ref<ShoppingListGrouped | null>(null);
const quickName = ref("");
const showStaples = ref(false);
const syncing = ref(false);

function fmtDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function getDateRange() {
  const now = new Date();
  const today = fmtDate(now);
  const monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  return { today, weekStart: fmtDate(monday), weekEnd: fmtDate(sunday) };
}

const isEmpty = computed(() => {
  if (!shopping.value) return true;
  const freshCount = Object.values(shopping.value.fresh_groups || {}).reduce(
    (sum, arr) => sum + arr.length,
    0
  );
  return freshCount === 0 && (shopping.value.staples || []).length === 0;
});

async function loadShopping() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  shopping.value = await kitchenApi.getShopping();
}

onShow(() => {
  loadShopping();
});

async function syncFromWeekMenu() {
  if (syncing.value) return;
  syncing.value = true;
  try {
    const { weekStart, weekEnd } = getDateRange();
    shopping.value = await kitchenApi.generateShopping({ start_date: weekStart, end_date: weekEnd });
    const totalFresh = Object.values(shopping.value.fresh_groups).reduce((s, a) => s + a.length, 0);
    uni.showToast({ title: `已同步 ${totalFresh} 项生鲜`, icon: "success" });
  } finally {
    syncing.value = false;
  }
}

async function syncFromTodayMenu() {
  if (syncing.value) return;
  syncing.value = true;
  try {
    const { today } = getDateRange();
    shopping.value = await kitchenApi.generateShopping({ start_date: today, end_date: today });
    const totalFresh = Object.values(shopping.value.fresh_groups).reduce((s, a) => s + a.length, 0);
    uni.showToast({ title: `已按今日同步 ${totalFresh} 项`, icon: "success" });
  } finally {
    syncing.value = false;
  }
}

async function toggleItem(item: ShoppingItem) {
  await kitchenApi.toggleShoppingItem(item.id, !item.checked);
  await loadShopping();
}

async function removeItem(id: number) {
  await kitchenApi.deleteShoppingItem(id);
  uni.showToast({ title: "已移除", icon: "none" });
  await loadShopping();
}

async function handleQuickAdd() {
  if (!quickName.value.trim() || !shopping.value) return;
  await kitchenApi.addShoppingItem({
    week_key: shopping.value.week_key,
    ingredient_name: quickName.value.trim(),
  });
  quickName.value = "";
  uni.showToast({ title: "已加入清单", icon: "success" });
  await loadShopping();
}
</script>
