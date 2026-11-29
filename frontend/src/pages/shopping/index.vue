<template>
  <view class="page-wrap">
    <!-- Summary -->
    <view class="card" style="display: flex; justify-content: space-between; align-items: center;">
      <view>
        <view style="font-size: 32rpx; font-weight: 700;">本周买菜清单</view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 6rpx;">
          待买生鲜 {{ shopping?.fresh_remaining || 0 }} 项 · 家人勾选同步
        </view>
      </view>
      <text class="badge-green">{{ shopping?.week_key || "本周" }}</text>
    </view>

    <!-- Manual Quick Add -->
    <view style="display: flex; gap: 14rpx;">
      <input
        v-model="quickName"
        placeholder="顺手加一项（如：鲜牛奶、香菜）"
        style="flex: 1; background: #fff; border: 2rpx solid #efe7dc; border-radius: 20rpx; padding: 18rpx 22rpx; font-size: 26rpx;"
      />
      <view class="btn-primary" style="padding: 18rpx 28rpx;" @tap="handleQuickAdd">+ 加购</view>
    </view>

    <!-- Fresh Groups -->
    <view
      v-for="(items, cat) in shopping?.fresh_groups || {}"
      :key="cat"
      class="card"
      style="display: flex; flex-direction: column; gap: 14rpx;"
    >
      <view style="font-size: 24rpx; font-weight: 700; color: #7e7267;">{{ cat }}</view>
      <view
        v-for="item in items"
        :key="item.id"
        style="display: flex; justify-content: space-between; align-items: center; padding: 14rpx 12rpx; border-radius: 16rpx;"
        :style="{ background: item.checked ? '#faf7f2' : 'transparent' }"
        @tap="toggleItem(item)"
      >
        <view style="flex: 1;">
          <view
            style="font-size: 28rpx; font-weight: 600;"
            :style="{ textDecoration: item.checked ? 'line-through' : 'none', opacity: item.checked ? 0.5 : 1 }"
          >
            {{ item.checked ? "✓ " : "○ " }}{{ item.ingredient_name }}
          </view>
          <view style="font-size: 22rpx; color: #7e7267; margin-top: 4rpx;">
            {{ item.source_recipes.join("、") }}
          </view>
        </view>
        <text style="font-size: 26rpx; font-weight: 600; color: #d95d39;">{{ item.amount_display }}</text>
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
          style="display: flex; justify-content: space-between; padding: 10rpx 0; border-top: 2rpx solid #efe7dc;"
          @tap="toggleItem(s)"
        >
          <text :style="{ opacity: s.checked ? 0.5 : 1 }">
            {{ s.checked ? "✓ " : "○ " }}{{ s.ingredient_name }}
          </text>
          <text style="font-size: 22rpx; color: #7e7267;">{{ s.source_recipes.join("、") }}</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onShow } from "@dcloudio/uni-app";
import { kitchenApi, type ShoppingItem, type ShoppingListGrouped } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const shopping = ref<ShoppingListGrouped | null>(null);
const quickName = ref("");
const showStaples = ref(false);

async function loadShopping() {
  const ok = await userStore.ensureAuthenticated();
  if (!ok) return;
  shopping.value = await kitchenApi.getShopping();
}

onShow(() => {
  loadShopping();
});

async function toggleItem(item: ShoppingItem) {
  await kitchenApi.toggleShoppingItem(item.id, !item.checked);
  await loadShopping();
}

async function handleQuickAdd() {
  if (!quickName.value.trim() || !shopping.value) return;
  await kitchenApi.addShoppingItem({
    week_key: shopping.value.week_key,
    ingredient_name: quickName.value.trim(),
  });
  quickName.value = "";
  await loadShopping();
}
</script>
