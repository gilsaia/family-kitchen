<template>
  <view v-if="recipe && currentStep" class="page-wrap">
    <view style="display: flex; justify-content: space-between; align-items: center;">
      <text class="badge-green">☀️ 屏幕已常亮</text>
      <text style="font-size: 26rpx; font-weight: 700; color: #7e7267;">
        步骤 {{ stepIndex + 1 }} / {{ recipe.steps.length }}
      </text>
    </view>

    <!-- Visual Step Progress Bar -->
    <view style="height: 12rpx; border-radius: 999rpx; background: #efe7dc; overflow: hidden;">
      <view
        style="height: 100%; border-radius: 999rpx; background: #d95d39; transition: width 0.25s;"
        :style="{ width: `${((stepIndex + 1) / recipe.steps.length) * 100}%` }"
      ></view>
    </view>

    <!-- Big Step Card -->
    <view class="card" style="padding: 40rpx 32rpx; display: flex; flex-direction: column; gap: 24rpx;">
      <view style="font-size: 26rpx; font-weight: 600; color: #d95d39;">{{ recipe.title }}</view>
      <view style="font-size: 40rpx; font-weight: 700;">{{ currentStep.title }}</view>
      <view style="font-size: 32rpx; line-height: 1.7;">{{ currentStep.detail }}</view>

      <view v-if="currentStep.timer_sec > 0">
        <view
          v-if="timerLeft > 0"
          style="background: #fdeee8; padding: 24rpx; border-radius: 22rpx; display: flex; justify-content: space-between; align-items: center;"
        >
          <text style="font-size: 38rpx; font-weight: 700; color: #d95d39;">⏱ {{ formattedTimer }}</text>
          <view class="btn-soft" @tap="stopTimer">停止</view>
        </view>
        <view v-else class="btn-soft" style="padding: 22rpx;" @tap="startTimer(currentStep.timer_sec)">
          ⏱ 开启本步倒计时（{{ Math.ceil(currentStep.timer_sec / 60) }} 分钟 / {{ currentStep.timer_sec }} 秒）
        </view>
      </view>
    </view>

    <view v-if="recipe.key_points.length" class="keypoint-box" style="font-size: 26rpx;">
      💡 {{ recipe.key_points[Math.min(stepIndex, recipe.key_points.length - 1)] }}
    </view>

    <!-- Step Controls -->
    <view style="display: flex; gap: 18rpx;">
      <view class="card" style="flex: 1; text-align: center; font-weight: 700;" @tap="prevStep">← 上一步</view>
      <view v-if="!isLast" class="btn-primary" style="flex: 1;" @tap="nextStep">下一步 →</view>
      <view v-else class="btn-primary" style="flex: 1; background: #3e8e63;" @tap="finishCooking">✓ 做好了</view>
    </view>

    <!-- Practice Log Input on Last Step -->
    <view v-if="isLast" class="card" style="display: flex; flex-direction: column; gap: 16rpx;">
      <view style="font-size: 26rpx; font-weight: 700;">😋 顺手记一句实践心得</view>
      <textarea
        v-model="feedback"
        placeholder="如：这次生抽咸了半勺、青椒先干煸更香..."
        style="width: 100%; height: 140rpx; background: #faf7f2; border-radius: 16rpx; padding: 18rpx; box-sizing: border-box;"
      />
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad, onUnload } from "@dcloudio/uni-app";
import { kitchenApi, type Recipe } from "@/api/kitchen";
import { useUserStore } from "@/stores/user";

const userStore = useUserStore();
const recipe = ref<Recipe | null>(null);
const stepIndex = ref(0);
const feedback = ref("");
const timerLeft = ref(0);
let timerHandle: any = null;

const currentStep = computed(() => recipe.value?.steps[stepIndex.value] || null);
const isLast = computed(() => Boolean(recipe.value && stepIndex.value >= recipe.value.steps.length - 1));
const formattedTimer = computed(() => {
  const m = Math.floor(timerLeft.value / 60);
  const s = timerLeft.value % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
});

onLoad(async (opts: any) => {
  uni.setKeepScreenOn({ keepScreenOn: true });
  const id = Number(opts?.id || 0);
  if (id) {
    recipe.value = await kitchenApi.getRecipe(id);
  }
});

onUnload(() => {
  stopTimer();
  uni.setKeepScreenOn({ keepScreenOn: false });
});

function startTimer(sec: number) {
  stopTimer();
  timerLeft.value = sec;
  timerHandle = setInterval(() => {
    timerLeft.value -= 1;
    if (timerLeft.value <= 0) {
      stopTimer();
      uni.vibrateLong({});
      uni.showToast({ title: "⏰ 倒计时结束！", icon: "none" });
    }
  }, 1000);
}

function stopTimer() {
  if (timerHandle) {
    clearInterval(timerHandle);
    timerHandle = null;
  }
  timerLeft.value = 0;
}

function prevStep() {
  if (stepIndex.value > 0) {
    stopTimer();
    stepIndex.value -= 1;
  }
}

function nextStep() {
  if (recipe.value && stepIndex.value < recipe.value.steps.length - 1) {
    stopTimer();
    stepIndex.value += 1;
  }
}

async function finishCooking() {
  if (!recipe.value) return;
  const log = await kitchenApi.createCookingLog(recipe.value.id, {
    rating: 5,
    feedback: feedback.value.trim(),
  });
  if (feedback.value.trim() && userStore.canUseAi) {
    await kitchenApi.mergeFeedbackTask({ recipe_id: recipe.value.id, log_id: log.id });
    uni.showToast({ title: "已记录，DeepSeek 正在整理更新", icon: "success" });
  } else {
    uni.showToast({ title: "已记录本次做菜！", icon: "success" });
  }
  setTimeout(() => uni.navigateBack(), 600);
}
</script>
