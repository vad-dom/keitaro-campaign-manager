<script setup>
import { useRoute } from 'vue-router';

const route = useRoute();
</script>

<template>
  <header class="app-header">
    <div class="app-header__brand">
      <span class="app-header__mark" aria-hidden="true">⌘</span>
      <span class="app-header__title">Keitaro Campaign Manager</span>
    </div>
    <nav class="app-header__nav" aria-label="Навигация">
      <span
        class="app-header__link"
        :class="{ 'app-header__link--active': route.name === 'home' }"
      >
        Главная
      </span>
    </nav>
  </header>
</template>
