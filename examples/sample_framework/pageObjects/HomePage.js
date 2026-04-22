const { expect } = require('@playwright/test');
const { homePageLocators } = require('../pages/HomePage');

class HomePage {
  constructor(page) {
    this.page = page;
  }

  
  async verifyPageTitle(expectedText) {
    const actualText = expectedText ?? '';
    await expect(this.page).toContainText(actualText || "title title");
  }

  async selectFirstProduct(){
    const target = this.page.getByRole('combobox', { name: /first\ product\ first\ product/i }).first();
    await target.selectOption({ label: value });
  }

  async clickAddToCartButton(){
    await this.page.locator('[data-testid="login-button"]').click();
  }

   async clickCartButton(){
    await this.page.locator('[data-testid="login-button"]').click();
  }

   async verifyProductInCart(expectedText){
    const actualText = expectedText ?? '';
    await expect(this.page.locator('[data-testid="login-button"]')).toContainText(actualText || 'product in cart');
  }
   
   async clickCheckoutButton(){
  await this.page.locator('[data-testid="login-button"]').click();
}
}

module.exports = { HomePage };
