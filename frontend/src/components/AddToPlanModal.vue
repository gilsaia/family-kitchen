<template>
  <view
    v-if="visible"
    style="position: fixed; left: 0; right: 0; top: 0; bottom: 0; background: rgba(43, 36, 30, 0.48); z-index: 999; display: flex; flex-direction: column; justify-content: flex-end;"
    @tap="close"
  >
    <view
      style="background: #fff; border-radius: 32rpx 32rpx 0 0; padding: 32rpx 28rpx 44rpx; display: flex; flex-direction: column; gap: 24rpx;"
      @tap.stop
    >
      <!-- Header -->
      <view style="display: flex; justify-content: space-between; align-items: center;">
        <view style="flex: 1; min-width: 0; padding-right: 16rpx;">
          <view style="font-size: 32rpx; font-weight: 700; color: #2b241e;">排入哪一天？</view>
          <view style="font-size: 24rpx; color: #d95d39; margin-top: 4rpx; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
            {{ recipeTitle }}
          </view>
        </view>
        <view
          style="width: 56rpx; height: 56rpx; border-radius: 999rpx; background: #faf7f2; display: flex; align-items: center; justify-content: center; font-size: 32rpx; color: #7e7267;"
          @tap="close"
        >
          ×
        </view>
      </view>

      <!-- Quick 7-Day Date Strip -->
      <view style="display: flex; flex-direction: column; gap: 12rpx;">
        <view style="display: flex; justify-content: space-between; align-items: center;">
          <text style="font-size: 24rpx; font-weight: 600; color: #7e7267;">选择日期</text>
          <picker mode="date" :value="selectedDate" :start="todayStr" @change="onCustomDateChange">
            <text style="font-size: 24rpx; color: #d95d39; font-weight: 600;">
              📅 更多日期（{{ selectedDate }}）▾
            </text>
          </picker>
        </view>
        <view style="display: grid; grid-template-columns: repeat(7, 1fr); gap: 8rpx;">
          <view
            v-for="day in quickDays"
            :key="day.dateStr"
            style="padding: 14rpx 4rpx; border-radius: 18rpx; text-align: center; border: 2rpx solid #efe7dc;"
            :style="selectedDate === day.dateStr ? 'background:#d95d39;color:#fff;border-color:#d95d39;' : 'background:#faf7f2;color:#2b241e;'"
            @tap="selectedDate = day.dateStr"
          >
            <view style="font-size: 20rpx; opacity: 0.85;">{{ day.topLabel }}</view>
            <view style="font-size: 24rpx; font-weight: 700; margin-top: 4rpx;">{{ day.bottomLabel }}</view>
          </view>
        </view>
      </view>

      <!-- Meal Type Picker -->
      <view style="display: flex; flex-direction: column; gap: 12rpx;">
        <text style="font-size: 24rpx; font-weight: 600; color: #7e7267;">选择餐次</text>
        <view style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 14rpx;">
          <view
            v-for="m in mealOptions"
            :key="m.value"
            style="padding: 18rpx 10rpx; border-radius: 20rpx; text-align: center; font-size: 26rpx; font-weight: 600; border: 2rpx solid #efe7dc;"
            :style="selectedMeal === m.value ? 'background:#fdeee8;color:#d95d39;border-color:#d95d39;' : 'background:#faf7f2;color:#7e7267;'"
            @tap="selectedMeal = m.value"
          >
            {{ m.label }}
          </view>
        </view>
      </view>

      <!-- Confirm CTA -->
      <view class="btn-primary" style="padding: 22rpx;" @tap="confirmAdd">
        {{ submitting ? "正在写入菜单..." : `确认加入 ${shortDateLabel} ${mealLabel}` }}
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { kitchenApi } from "@/api/kitchen";

const props = defineProps<{
  visible: boolean;
  recipeId: number;
  recipeTitle: string;
  defaultDate?: string;
}>();

const emit = defineEmits<{
  (e: "update:visible", val: boolean): void;
  (e: "added", payload: { planDate: string; mealType: string }): void;
}>();

function formatDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const today = new Date();
const todayStr = formatDate(today);
const selectedDate = ref(todayStr);
const selectedMeal = ref<"breakfast" | "lunch" | "dinner">("dinner");
const submitting = ref(false);

const mealOptions = [
  { value: "breakfast" as const, label: "🌅 早餐" },
  { value: "lunch" as const, label: "☀️ 午餐" },
  { value: "dinner" as const, label: "🌙 晚餐" },
];

const quickDays = computed(() => {
  const weekdays = ["日", "一", "二", "三", "四", "五", "六"];
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(today);
    d.setDate(today.getDate() + i);
    const dateStr = formatDate(d);
    const topLabel = i === 0 ? "今天" : i === 1 ? "明天" : i === 2 ? "后天" : `周${weekdays[d.getDay()]}`;
    const bottomLabel = `${d.getMonth() + 1}/${d.getDate()}`;
    return { dateStr, topLabel, bottomLabel };
  });
});

const mealLabel = computed(() =>
  selectedMeal.value === "breakfast" ? "早餐" : selectedMeal.value === "lunch" ? "午餐" : "晚餐"
);

const shortDateLabel = computed(() => {
  if (selectedDate.value === todayStr) return "今天";
  const parts = selectedDate.value.split("-");
  if (parts.length === 3) return `${Number(parts[1])}/${Number(parts[2])}`;
  return selectedDate.value;
});

watch(
  () => props.visible,
  (val) => {
    if (val) {
      const remembered = props.defaultDate || uni.getStorageSync("target_plan_date") || todayStr;
      selectedDate.value = remembered;
    }
  }
);

function onCustomDateChange(e: any) {
  const val = e?.detail?.value;
  if (val) selectedDate.value = val;
}

function close() {
  emit("update:visible", false);
}

async function confirmAdd() {
  if (submitting.value || !props.recipeId) return;
  submitting.value = true;
  try {
    await kitchenApi.addMealPlan({
      plan_date: selectedDate.value,
      meal_type: selectedMeal.value,
      recipe_id: props.recipeId,
    });
    uni.setStorageSync("target_plan_date", selectedDate.value);
    uni.showToast({
      title: `已加入 ${shortDateLabel.value}${mealLabel.value}`,
      icon: "success",
    });
    emit("added", { planDate: selectedDate.value, mealType: selectedMeal.value });
    emit("update:visible", false);
  } catch (err: any) {
    uni.showToast({ title: err?.message || "加入失败，请重试", icon: "none" });
  } finally {
    submitting.value = false;
  }
}
</script>
