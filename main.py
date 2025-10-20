from twitter import Twitter

from browser import Browser

browser = Browser(proxy=None)
account = Twitter(twitter_token="14f87fe5c4a2908ec8155088a676fe345290a725", browser=browser)
soup = account.prepare_account()

user_id=account.get_user_id("Anderso63790795")
reply_response = account.reply(text="Onr more try, daddy :) ", reply_to_tweet_id="1980392030095413680")
print(reply_response)