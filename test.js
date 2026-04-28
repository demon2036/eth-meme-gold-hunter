const TwoCaptcha = require("@2captcha/captcha-solver");

const apiKey = process.env.TWOCAPTCHA_API_KEY || "702e9b372d0b511dc4dfd56aaab33920";
const mode = process.argv[2] || "hcaptcha";
const solver = new TwoCaptcha.Solver(apiKey);

async function runHCaptcha() {
  return solver.hcaptcha({
    pageurl: "https://chatgpt.com",
    sitekey: "c7faac4c-1cd7-4b1b-b2d4-42ba98d09c7a",
  });
}

async function runRecaptcha() {
  return solver.recaptcha({
    pageurl: "https://www.google.com/recaptcha/api2/demo",
    googlekey: "6Lc_aX0UAAAAABxQJkM5fXKjJv4dQ7zjI5fP6ZwC",
  });
}

async function main() {
  try {
    const balance = await solver.balance();
    console.log("balance:", balance);

    const result = mode === "recaptcha" ? await runRecaptcha() : await runHCaptcha();
    console.log("solve result:", result);
  } catch (err) {
    const raw = err && (err.err || err.code || err);
    const message = err && err.message ? err.message : String(err);
    console.error("raw error code:", raw);
    console.error("error message:", message);

    if (String(raw) === "ERROR_METHOD_CALL") {
      console.error("hint: 2captcha rejected this captcha method/params on server side.");
      console.error("hint: this is not a local npm/runtime error.");
      console.error("hint: run `node test.js recaptcha` to verify the account can submit other task types.");
    }
  }
}

main();
