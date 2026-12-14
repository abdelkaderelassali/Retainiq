import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  timeout: 30000,
  workers: 1,
  use: {baseURL:'http://localhost:8501',channel:'msedge',headless:true,viewport:{width:1600,height:1050},trace:'retain-on-failure'},
  reporter: 'list',
})

