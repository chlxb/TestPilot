import { defineStore } from 'pinia'

export const useLayout = defineStore('layout', {
  state: () => ({ collapsed: false }),
  actions: {
    toggle() {
      this.collapsed = !this.collapsed
    },
  },
})
