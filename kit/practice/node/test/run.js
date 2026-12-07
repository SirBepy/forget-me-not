const assert = require('assert');
const { totalCents } = require('../src/checkout/cart');

assert.strictEqual(totalCents([{ cents: 2 }, { cents: 3 }]), 5);
console.log('1 test passed');
