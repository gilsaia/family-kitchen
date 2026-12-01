<template>
  <view v-if="recipe" class="page-wrap">
    <view class="magazine-card">
      <image
        v-if="recipe.cover_url"
        :src="recipe.cover_url"
        mode="aspectFill"
        style="width: 100%; height: 360rpx; display: block; background: #faf7f2;"
        @tap="previewImage(recipe.cover_url)"
      />
      <view v-else class="magazine-accent"></view>
      <view style="padding: 30rpx;">
        <view style="display: flex; justify-content: space-between; align-items: center;">
          <text style="font-size: 38rpx; font-weight: 700;">{{ recipe.title }}</text>
          <text class="badge-primary">V{{ recipe.version }}</text>
        </view>
        <view style="font-size: 24rpx; color: #7e7267; margin-top: 10rpx;">
          {{ recipe.category }} · ⏱ {{ recipe.prep_minutes }}分钟 · {{ recipe.difficulty }}
        </view>
        <view style="display: flex; gap: 16rpx; margin-top: 26rpx;">
          <view class="btn-primary" style="flex: 1;" @tap="openCookMode">🔥 进入烹饪模式</view>
          <view class="btn-soft" @tap="planModalVisible = true">+ 加入菜单</view>
        </view>
      </view>
    </view>

    <view v-if="recipe.key_points.length" class="keypoint-box">
      <view style="font-size: 26rpx; font-weight: 700; color: #c48319; margin-bottom: 12rpx;">
        💡 火候与防翻车关键点
      </view>
      <view v-for="(kp, idx) in recipe.key_points" :key="idx" style="font-size: 26rpx; margin-top: 8rpx;">
        • {{ kp }}
      </view>
    </view>

    <view class="card">
      <view style="font-size: 28rpx; font-weight: 700; margin-bottom: 14rpx;">🥬 结构化用料</view>
      <view
        v-for="(ing, idx) in recipe.ingredients"
        :key="idx"
        style="display: flex; justify-content: space-between; padding: 12rpx 0; border-top: 2rpx solid #efe7dc;"
      >
        <text>{{ ing.name }}<text v-if="ing.is_staple" style="color: #7e7267; font-size: 22rpx;"> (常备)</text></text>
        <text style="font-weight: 600; color: #d95d39;">{{ ing.amount }}{{ ing.unit || "" }}</text>
      </view>
    </view>

    <view class="card" style="display: flex; flex-direction: column; gap: 20rpx;">
      <view style="font-size: 28rpx; font-weight: 700;">🍳 做法步骤</view>
      <view v-for="st in recipe.steps" :key="st.order" style="display: flex; gap: 18rpx;">
        <view
          style="width: 44rpx; height: 44rpx; border-radius: 999rpx; background: #d95d39; color: #fff; text-align: center; line-height: 44rpx; font-weight: 700; font-size: 24rpx; flex-shrink: 0;"
        >
          {{ st.order }}
        </view>
        <view style="flex: 1;">
          <view style="font-weight: 700; font-size: 28rpx;">{{ st.title }}</view>
          <view style="font-size: 26rpx; color: #7e7267; margin-top: 6rpx;">{{ st.detail }}</view>
          <image
            v-if="st.image_url"
            :src="st.image_url"
            mode="widthFix"
            lazy-load
            style="width: 100%; border-radius: 16rpx; margin-top: 14rpx; display: block; background: #faf7f2;"
            @tap="previewImage(st.image_url)"
          />
        </view>
      </view>
    </view>

    <view class="card" style="display: flex; flex-direction: column; gap: 14rpx;">
      <view style="font-size: 28rpx; font-weight: 700;">📝 我家实践复盘</view>
      <view v-if="!recipe.cooking_logs?.length" style="font-size: 24rpx; color: #7e7267;">
        暂无复盘记录，进入烹饪模式做完后可一键记录并让 DeepSeek 内化。
      </view>
      <view
        v-for="log in recipe.cooking_logs"
        :key="log.id"
        style="background: #faf7f2; padding: 18rpx; border-radius: 18rpx; font-size: 26rpx;"
      >
        <text style="color: #d95d39; font-weight: 600; margin-right: 12rpx;">{{ log.cooked_on }}</text>
        <text>{{ log.feedback }}</text>
      </view>
    </view>

    <view
      v-if="recipe.stage !== 'catalog'"
      style="text-align: center; padding: 12rpx 0 24rpx;"
    >
      <text
        style="font-size: 24rpx; color: #d95d39; background: #fdeee8; padding: 14rpx 32rpx; border-radius: 999rpx;"
        @tap="confirmDeleteRecipe"
      >
        🗑 删除这道家庭菜谱
      </text>
    </view>

    <AddToPlanModal
      v-model:visible="planModalVisible"
      :recipe-id="recipe.id"
      :recipe-title="recipe.title"
    />
  </view>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { kitchenApi, type Recipe } from "@/api/kitchen";
import AddToPlanModal from "@/components/AddToPlanModal.vue";

const recipe = ref<Recipe | null>(null);
const recipeId = ref(0);
const planModalVisible = ref(false);

onLoad(async (opts: any) => {
  recipeId.value = Number(opts?.id || 0);
  if (recipeId.value) {
    recipe.value = await kitchenApi.getRecipe(recipeId.value);
  }
});

function openCookMode() {
  uni.navigateTo({ url: `/pages/cook-mode/index?id=${recipeId.value}` });
}

function previewImage(url: string) {
  if (!url || !recipe.value) return;
  const allUrls: string[] = [];
  if (recipe.value.cover_url) allUrls.push(recipe.value.cover_url);
  for (const st of recipe.value.steps || []) {
    if (st.image_url && !allUrls.includes(st.image_url)) allUrls.push(st.image_url);
  }
  uni.previewImage({
    current: url,
    urls: allUrls.length ? allUrls : [url],
  });
}

function confirmDeleteRecipe() {
  if (!recipe.value) return;
  uni.showModal({
    title: "删除菜谱",
    content: `确定要删除「${recipe.value.title}」吗？`,
    confirmColor: "#d95d39",
    success: async (res) => {
      if (!res.confirm || !recipe.value) return;
      try {
        await kitchenApi.deleteRecipe(recipe.value.id);
        uni.showToast({ title: "已删除菜谱", icon: "success" });
        setTimeout(() => uni.navigateBack(), 450);
      } catch (e: any) {
        uni.showToast({ title: e?.message || "删除失败", icon: "none" });
      }
    },
  });
}
</script>
