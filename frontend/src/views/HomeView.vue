<script setup>
import { onMounted, ref } from 'vue';

import HealthStatusCard from '../components/HealthStatusCard.vue';

const loading = ref(true);
const health = ref(null);
const errorMessage = ref('');

async function loadHealth() {
  loading.value = true;
  health.value = null;
  errorMessage.value = '';

  try {
    const response = await fetch('/api/health', {
      signal: AbortSignal.timeout(5000),
    });
    const body = await response.json().catch(() => null);

    if (!response.ok) {
      const detail =
        body && typeof body.detail === 'string'
          ? body.detail
          : `HTTP ${response.status}`;
      errorMessage.value = `Backend ответил ошибкой: ${detail}`;
      return;
    }

    if (
      !body ||
      typeof body.status !== 'string' ||
      typeof body.database !== 'string'
    ) {
      errorMessage.value = 'Получен неожиданный формат ответа API.';
      return;
    }

    health.value = {
      status: body.status,
      database: body.database,
    };
  } catch {
    errorMessage.value =
      'Не удалось связаться с API. Убедитесь, что сервис backend запущен.';
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  loadHealth();
});
</script>

<template>
  <div class="home">
    <section class="panel">
      <h1 class="panel__title">Проверка каркаса</h1>
      <p class="panel__lead">
        Стартовая страница этапа 1. Запрос идёт на наш backend через прокси Vite
        (<code>/api/health</code>), без прямого обращения к Keitaro.
      </p>

      <HealthStatusCard
        :loading="loading"
        :health="health"
        :error-message="errorMessage"
        @retry="loadHealth"
      />
    </section>

    <p class="home__footnote">
      Полноценные формы создания кампании и редактор появятся на следующих
      этапах.
    </p>
  </div>
</template>
