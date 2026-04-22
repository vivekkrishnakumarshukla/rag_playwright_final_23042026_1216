const { expect } = require('@playwright/test');
const { loginPageLocators } = require('../pages/LoginPage');
const { homePageLocators } = require('../pages/HomePage');

class LoginPage {
  constructor(page) {
    this.page = page;
  }

  async open(url) {
    await this.page.goto(url);
    await this.page.waitForLoadState('domcontentloaded');
  }

  async enterUsername(value) {
    await this.page.goto(value);
    await expect(this.page.locator('[data-testid="login-button"]')).toBeVisible();
  }

  async enterPassword(value) {
  await this.page.locator("[data-testid='password']").fill(value);
}
  

  async clickLoginButton() {
  await this.page.locator("[data-testid='login-button']").click();
  await expect(this.page).toHaveTitle(/dashboard/i);
}

  async verifyProductsTitle(expectedText = 'Products') {
  await this.page.goto(expectedText);
  await expect(this.page.locator('[data-testid="login-button"]')).toBeVisible();
  await expect(this.page).toHaveTitle(/dashboard/i);
}

  
}

module.exports = { LoginPage };
