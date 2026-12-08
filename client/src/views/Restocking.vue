<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const { t, currentCurrency, translateProductName } = useI18n()

const BUDGET_STEP = 100
// Lower rank = restocked first
const TREND_RANK = { increasing: 0, stable: 1, decreasing: 2 }

const forecasts = ref([])
const loading = ref(true)
const error = ref(null)
const budget = ref(0)

const submitting = ref(false)
const submitError = ref(null)
const placedOrderId = ref(null)

// A new budget means a new recommendation list, so the last order's banner no longer describes it
watch(budget, () => {
  placedOrderId.value = null
  submitError.value = null
})

// Slider max = cost of restocking every item in full, rounded up so the max is reachable on the step grid
const maxBudget = computed(() => {
  const total = forecasts.value.reduce((sum, f) => sum + f.forecasted_demand * f.unit_cost, 0)
  return Math.ceil(total / BUDGET_STEP) * BUDGET_STEP
})

const loadForecasts = async () => {
  try {
    loading.value = true
    error.value = null
    forecasts.value = await api.getDemandForecasts()
    // Start at 50% of max, snapped to the step so the thumb lands on a valid value
    budget.value = Math.round((maxBudget.value * 0.5) / BUDGET_STEP) * BUDGET_STEP
  } catch (err) {
    error.value = 'Failed to load demand forecasts: ' + err.message
    console.error('Load error:', err)
  } finally {
    loading.value = false
  }
}

// Ranking: trend first (increasing > stable > decreasing), then biggest demand growth
// (forecasted - current) first. Greedy fill: walk the ranked list and take each item whole
// if it fits in the remaining budget; items that don't fit are skipped so cheaper,
// lower-ranked items can still use the leftover budget.
const recommendations = computed(() => {
  const ranked = forecasts.value
    // quantity must be > 0 for the order API
    .filter(f => f.forecasted_demand > 0)
    .map(f => ({
      ...f,
      quantity: f.forecasted_demand,
      cost: f.forecasted_demand * f.unit_cost
    }))
    .sort((a, b) =>
      (TREND_RANK[a.trend] ?? 3) - (TREND_RANK[b.trend] ?? 3) ||
      (b.forecasted_demand - b.current_demand) - (a.forecasted_demand - a.current_demand)
    )

  let remaining = budget.value
  const picked = []
  for (const item of ranked) {
    if (item.cost <= remaining) {
      picked.push(item)
      remaining -= item.cost
    }
  }
  return picked
})

const totalCost = computed(() => recommendations.value.reduce((sum, i) => sum + i.cost, 0))
const remainingBudget = computed(() => budget.value - totalCost.value)
const longestLeadTime = computed(() => Math.max(0, ...recommendations.value.map(i => i.lead_time_days)))

const fmt = (amount) => formatCurrency(amount, currentCurrency.value)

const placeOrder = async () => {
  if (submitting.value || recommendations.value.length === 0) return
  submitting.value = true
  submitError.value = null
  placedOrderId.value = null
  try {
    const order = await api.createRestockingOrder({
      budget: budget.value,
      items: recommendations.value.map(i => ({ item_sku: i.item_sku, quantity: i.quantity }))
    })
    placedOrderId.value = order.id
  } catch (err) {
    const detail = err.response?.data?.detail
    // FastAPI 422 returns detail as an array of objects, so stringify non-strings
    submitError.value = detail
      ? (typeof detail === 'string' ? detail : JSON.stringify(detail))
      : t('restocking.submitError')
  } finally {
    submitting.value = false
  }
}

onMounted(loadForecasts)
</script>

<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <label for="budget-slider" class="budget-label">
          {{ t('restocking.budgetLabel') }}: <strong>{{ fmt(budget) }}</strong>
        </label>
        <input
          id="budget-slider"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="maxBudget"
          :step="BUDGET_STEP"
          :aria-valuetext="fmt(budget)"
        />
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemsSelected') }}</div>
          <div class="stat-value">{{ recommendations.length }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ fmt(totalCost) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ fmt(remainingBudget) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.longestLeadTime') }}</div>
          <div class="stat-value">{{ t('restocking.days', { n: longestLeadTime }) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendedItems') }} ({{ recommendations.length }})</h3>
          <button
            type="button"
            class="place-order-btn"
            :disabled="recommendations.length === 0 || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="placedOrderId" class="order-message success-message" role="status">
          {{ t('restocking.orderPlaced', { id: placedOrderId }) }}
          <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
        </div>
        <div v-if="submitError" class="order-message error-message" role="alert">{{ submitError }}</div>

        <div v-if="recommendations.length === 0" class="empty-note">{{ t('restocking.nothingFits') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.quantity') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineTotal') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in recommendations" :key="item.item_sku">
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ translateProductName(item.item_name) }}</td>
                <td>
                  <span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span>
                </td>
                <td>{{ item.quantity.toLocaleString() }}</td>
                <td>{{ formatCurrencyWithDecimals(item.unit_cost, currentCurrency, 2) }}</td>
                <td><strong>{{ fmt(item.cost) }}</strong></td>
                <td>{{ t('restocking.days', { n: item.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.budget-card {
  padding: 1.25rem 1.5rem;
  margin-bottom: 1.5rem;
}

.budget-label {
  display: block;
  margin-bottom: 0.75rem;
  color: #64748b;
  font-size: 0.875rem;
}

.budget-label strong {
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #0f172a;
  cursor: pointer;
}

.place-order-btn {
  padding: 0.5rem 1rem;
  background: #0f172a;
  color: white;
  border: 1px solid #0f172a;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 500;
  cursor: pointer;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  background: #e2e8f0;
  border-color: #e2e8f0;
  color: #64748b;
  cursor: not-allowed;
}

.order-message {
  margin: 0 1.5rem 1rem;
  padding: 0.75rem 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
}

.success-message {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.success-message a {
  margin-left: 0.5rem;
  color: #166534;
  font-weight: 600;
}

.error-message {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.empty-note {
  padding: 1.5rem;
  color: #64748b;
}
</style>
