import { apiRequest } from "./request";

export interface UserProfile {
  id: number;
  household_id: number;
  openid: string;
  nickname: string;
  avatar_url?: string | null;
  role: "owner" | "admin" | "member";
  membership_status: "pending" | "approved" | "rejected" | "revoked";
  ai_enabled: boolean;
  monthly_ai_quota: number;
  monthly_ai_used: number;
  quota_month: string;
  request_note?: string;
}

export interface IngredientItem {
  name: string;
  amount: string;
  unit?: string;
  category: string;
  is_staple: boolean;
  group?: string;
  note?: string;
}

export interface StepItem {
  order: number;
  title: string;
  detail: string;
  timer_sec: number;
  image_url?: string | null;
}

export interface CookingLog {
  id: number;
  recipe_id: number;
  cooked_on: string;
  rating: number;
  feedback: string;
  internalized: boolean;
}

export interface Recipe {
  id: number;
  household_id: number | null;
  title: string;
  stage: "catalog" | "candidate" | "house";
  source_type: string;
  source_url?: string | null;
  category: string;
  cuisine: string;
  prep_minutes: number;
  difficulty: string;
  summary: string;
  cover_url?: string | null;
  tags: string[];
  ingredients: IngredientItem[];
  steps: StepItem[];
  key_points: string[];
  family_notes: string;
  version: number;
  cooking_logs?: CookingLog[];
}

export interface MealPlan {
  id: number;
  plan_date: string;
  meal_type: "breakfast" | "lunch" | "dinner";
  recipe_id: number;
  servings: number;
  status: "planned" | "cooked";
  note: string;
  recipe: Recipe;
}

export interface ShoppingItem {
  id: number;
  week_key: string;
  ingredient_name: string;
  amount_display: string;
  category: string;
  is_staple: boolean;
  checked: boolean;
  source_recipes: string[];
}

export interface ShoppingListGrouped {
  week_key: string;
  fresh_remaining: number;
  fresh_groups: Record<string, ShoppingItem[]>;
  staples: ShoppingItem[];
}

export interface AgentTask {
  id: string;
  task_type: string;
  status: "pending" | "running" | "succeeded" | "failed";
  result_payload?: Record<string, any> | null;
  error_message?: string | null;
  total_tokens: number;
}

export interface FeedbackMessage {
  id: number;
  household_id: number;
  user_id?: number | null;
  author_nickname: string;
  category: "bug" | "idea" | "recipe";
  page_hint: string;
  content: string;
  status: "open" | "done" | "wontfix";
  admin_reply: string;
  created_at: string;
  updated_at: string;
}

export const kitchenApi = {
  // Users & Approval
  getMe: () => apiRequest<UserProfile>({ path: "/api/users/me" }),
  updateMe: (data: { nickname?: string; avatar_url?: string }) =>
    apiRequest<UserProfile>({ path: "/api/users/me", method: "PATCH", data }),
  listUsers: () => apiRequest<UserProfile[]>({ path: "/api/users" }),
  listPendingUsers: () => apiRequest<UserProfile[]>({ path: "/api/users/pending" }),
  approveUser: (userId: number, data: { ai_enabled: boolean; nickname?: string }) =>
    apiRequest<UserProfile>({ path: `/api/users/${userId}/approve`, method: "POST", data }),
  rejectUser: (userId: number) =>
    apiRequest<UserProfile>({ path: `/api/users/${userId}/reject`, method: "POST" }),
  adminUpdateUser: (userId: number, data: Partial<UserProfile>) =>
    apiRequest<UserProfile>({ path: `/api/users/${userId}`, method: "PATCH", data }),

  // Household BYOK AI Key Config (Admin only, write-only masked)
  getHouseholdAiConfig: () =>
    apiRequest<{
      household_id: number;
      provider: string;
      base_url: string;
      chat_model: string;
      web_model: string;
      reasoner_model: string;
      has_api_key: boolean;
      key_hint: string;
    }>({ path: "/api/household/ai-config" }),
  saveHouseholdAiConfig: (data: {
    api_key?: string;
    base_url?: string;
    chat_model?: string;
    web_model?: string;
    clear_api_key?: boolean;
  }) => apiRequest({ path: "/api/household/ai-config", method: "PUT", data }),

  // Recipes
  seedOpenRecipes: () =>
    apiRequest<{ status: string; created: number; updated: number; total_catalog: number; error?: string }>({
      path: "/api/household/seed-open-recipes",
      method: "POST",
    }),
  getSeedStatus: () =>
    apiRequest<{ status: string; created: number; updated: number; total_catalog: number; error?: string }>({
      path: "/api/household/seed-status",
    }),
  listRecipes: (params: { q?: string; stage?: string; category?: string; limit?: number } = {}) => {
    const query = Object.entries(params)
      .filter(([, v]) => v !== undefined && v !== "")
      .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`)
      .join("&");
    return apiRequest<{ total: number; items: Recipe[] }>({
      path: `/api/recipes${query ? `?${query}` : ""}`,
    });
  },
  getRecipe: (id: number) => apiRequest<Recipe>({ path: `/api/recipes/${id}` }),
  createRecipe: (data: {
    title: string;
    category: string;
    stage?: "candidate" | "house";
    prep_minutes?: number;
    ingredients?: Array<{ name: string; amount?: string }>;
    steps?: Array<{ order: number; title: string; detail: string; timer_sec?: number }>;
    family_notes?: string;
  }) => apiRequest<Recipe>({ path: "/api/recipes", method: "POST", data }),
  deleteRecipe: (id: number) => apiRequest<void>({ path: `/api/recipes/${id}`, method: "DELETE" }),
  forkRecipe: (id: number, targetStage: "candidate" | "house" = "candidate") =>
    apiRequest<Recipe>({ path: `/api/recipes/${id}/fork?target_stage=${targetStage}`, method: "POST" }),
  createCookingLog: (id: number, data: { rating: number; feedback: string }) =>
    apiRequest<CookingLog>({ path: `/api/recipes/${id}/logs`, method: "POST", data }),

  // Meal Plans
  listMealPlans: (startDate: string, endDate: string) =>
    apiRequest<MealPlan[]>({ path: `/api/meal-plans?start_date=${startDate}&end_date=${endDate}` }),
  addMealPlan: (data: { plan_date: string; meal_type: string; recipe_id: number; servings?: number }) =>
    apiRequest<MealPlan>({ path: "/api/meal-plans", method: "POST", data }),
  updateMealPlan: (id: number, data: { plan_date?: string; meal_type?: string; status?: string }) =>
    apiRequest<MealPlan>({ path: `/api/meal-plans/${id}`, method: "PATCH", data }),
  deleteMealPlan: (id: number) => apiRequest<void>({ path: `/api/meal-plans/${id}`, method: "DELETE" }),
  randomPick: (data: { plan_date?: string; count?: number }) =>
    apiRequest<Recipe[]>({ path: "/api/meal-plans/random-pick", method: "POST", data }),

  // Shopping
  getShopping: (weekKey?: string) =>
    apiRequest<ShoppingListGrouped>({
      path: `/api/shopping${weekKey ? `?week_key=${encodeURIComponent(weekKey)}` : ""}`,
    }),
  generateShopping: (data: { start_date: string; end_date: string; week_key?: string }) =>
    apiRequest<ShoppingListGrouped>({ path: "/api/shopping/generate", method: "POST", data }),
  addShoppingItem: (data: { week_key: string; ingredient_name: string; amount_display?: string }) =>
    apiRequest<ShoppingItem>({ path: "/api/shopping/items", method: "POST", data }),
  toggleShoppingItem: (id: number, checked: boolean) =>
    apiRequest<ShoppingItem>({ path: `/api/shopping/items/${id}`, method: "PATCH", data: { checked } }),
  deleteShoppingItem: (id: number) =>
    apiRequest<void>({ path: `/api/shopping/items/${id}`, method: "DELETE" }),

  // DeepSeek Agent (Skill-driven Kitchen Harness)
  parseRecipeTask: (data: { raw_text?: string; source_url?: string; user_notes?: string }) =>
    apiRequest<AgentTask>({ path: "/api/agent/parse-recipe", method: "POST", data }),
  researchRecipeTask: (data: { topic: string; preferences?: string }) =>
    apiRequest<AgentTask>({ path: "/api/agent/research-recipe", method: "POST", data }),
  searchRecipesTask: (data: { query: string; use_web_search?: boolean }) =>
    apiRequest<AgentTask>({ path: "/api/agent/search-recipes", method: "POST", data }),
  fridgePlanTask: (data: { ingredients: string[]; include_pantry?: boolean; dish_count?: number; preferences?: string }) =>
    apiRequest<AgentTask>({ path: "/api/agent/fridge-plan", method: "POST", data }),
  mergeFeedbackTask: (data: { recipe_id: number; log_id?: number; feedback_text?: string }) =>
    apiRequest<AgentTask>({ path: "/api/agent/merge-feedback", method: "POST", data }),
  planWeekTask: (data: { start_date: string; days?: number; diners?: number; preferences?: string }) =>
    apiRequest<AgentTask>({ path: "/api/agent/plan-week", method: "POST", data }),
  listAgentTasks: (limit = 8) =>
    apiRequest<AgentTask[]>({ path: `/api/agent/tasks?limit=${limit}` }),
  getAgentTask: (taskId: string) => apiRequest<AgentTask>({ path: `/api/agent/tasks/${taskId}` }),
  applyAgentTask: (taskId: string, targetStage: "candidate" | "house" = "candidate") =>
    apiRequest<Record<string, any>>({
      path: `/api/agent/tasks/${taskId}/apply`,
      method: "POST",
      data: { target_stage: targetStage },
    }),

  // Feedback / Guestbook Board
  listFeedback: () => apiRequest<{ open_count: number; items: FeedbackMessage[] }>({ path: "/api/feedback" }),
  createFeedback: (data: { category: "bug" | "idea" | "recipe"; page_hint?: string; content: string }) =>
    apiRequest<FeedbackMessage>({ path: "/api/feedback", method: "POST", data }),
  updateFeedback: (id: number, data: { status?: "open" | "done" | "wontfix"; admin_reply?: string }) =>
    apiRequest<FeedbackMessage>({ path: `/api/feedback/${id}`, method: "PATCH", data }),
  deleteFeedback: (id: number) => apiRequest<void>({ path: `/api/feedback/${id}`, method: "DELETE" }),
};
