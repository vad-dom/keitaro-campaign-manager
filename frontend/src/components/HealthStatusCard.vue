<script setup>
defineProps({
  loading: {
    type: Boolean,
    required: true,
  },
  health: {
    type: Object,
    default: null,
  },
  errorMessage: {
    type: String,
    default: '',
  },
});

defineEmits(['retry']);
</script>

<template>
  <div class="health-card" aria-live="polite">
    <h2 class="health-card__heading">Состояние API</h2>

    <div v-if="loading" class="health-card__state health-card__state--loading">
      <span class="spinner" aria-hidden="true"></span>
      <span>Загрузка ответа <code>GET /api/health</code>…</span>
    </div>

    <div
      v-else-if="errorMessage"
      class="health-card__state health-card__state--error"
      role="alert"
    >
      <p>{{ errorMessage }}</p>
      <button
        type="button"
        class="button button--secondary"
        @click="$emit('retry')"
      >
        Повторить
      </button>
    </div>

    <dl v-else-if="health" class="health-metrics">
      <div class="health-metrics__row">
        <dt>status</dt>
        <dd>
          <span class="badge badge--ok">{{ health.status }}</span>
        </dd>
      </div>
      <div class="health-metrics__row">
        <dt>database</dt>
        <dd>
          <span class="badge badge--ok">{{ health.database }}</span>
        </dd>
      </div>
    </dl>
  </div>
</template>
