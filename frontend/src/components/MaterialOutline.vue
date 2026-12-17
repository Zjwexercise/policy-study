<script setup>
defineProps({points:{type:Array,default:()=>[]}});
</script>
<template>
  <ol class="space-y-3 text-sm">
    <li v-for="(point,index) in points" :key="index" class="flex gap-3">
      <span class="shrink-0 rounded-full bg-rose-100 text-rose-700 w-6 h-6 text-xs flex items-center justify-center">{{ index+1 }}</span>
      <div class="min-w-0"><p class="font-semibold break-words"><span v-if="point.level" class="text-xs mr-2" :class="point.level===1?'text-rose-600':point.level===2?'text-amber-700':'text-slate-500'">P{{ point.level }} · {{ point.label }}</span>{{ point.title }}</p><p class="whitespace-pre-wrap break-words leading-relaxed text-slate-600 dark:text-slate-300 mt-1">{{ point.text }}</p></div>
    </li>
  </ol>
</template>
