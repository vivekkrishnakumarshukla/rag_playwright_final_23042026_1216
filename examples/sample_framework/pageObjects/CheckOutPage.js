const { expect } = require('@playwright/test');
const { checkOutPageLocators } = require('../pages/CheckoutPage');
const { checkOutPageLocators } = require('../pages/CheckOutPage');

class CheckOutPage {
  constructor(page) {
    this.page = page;
  }
    async enterFirstName(value) {
    await this.page.locator('#first-name').fill(value);
  } 
    async enterLastName(value) {
    await this.page.locator('#last-name').fill(value);
  } 
    async enterPostalCode(value) {
    await this.page.locator('#postal-code').fill(value);
  } 

    async clickContinueButton() {
    await this.page.locator('#continue').click();
  }

    async verifyPaymentInfoTitle(expectedText) {
    await expect(this.page.locator('.summary_info_label')).toHaveText(expectedText);
  }   

    async verifyshippingInformationTitle(expectedText) {
    await expect(this.page.locator('.summary_info_label')).toHaveText(expectedText);
  }   

    async verifyPriceTotal(expectedText) {
    await this.page.locator('#continue').click();
  }   
    async clickFinishButton() {
    await this.page.locator('#finish').click();
  }

    async clickBackHomeButton() {
    await expect(this.page).toHaveTitle(new RegExp("Products", 'i'));
  }
    



} module.exports = { CheckOutPage };
