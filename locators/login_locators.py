class LoginLocators:
    USERNAME_INPUT = (
        "input[type='email'], input[name*='user' i], input[name*='email' i], "
        "input[placeholder*='user' i], input[placeholder*='email' i]"
    )
    PASSWORD_INPUT = "input[type='password']"
    ERROR_MESSAGES = (
        "[role='alert'], .Mui-error, [class*='error' i], [class*='toast' i], [class*='snack' i]"
    )
    LOGIN_BUTTON = (
        "button:has-text('log in'), button:has-text('login'), "
        "button:has-text('sign in'), button[type='submit']"
    )
