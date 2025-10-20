from urllib.parse import urlparse, parse_qs
from random import uniform, randint
from json import loads, dumps
from bs4 import BeautifulSoup
from loguru import logger
from time import sleep
import re

from transaction import TransactionGenerator, MIGRATION_REGEX
from xpff import XPFFHeaderGenerator
from const import FOLLOW_FEATURES, REPLY_TWEET_FEATURES, TWEET_FEATURES, GET_TWEETS_FEATURES
from utils import parse_cookies, get_response_error_reason
from browser import Browser
from requests.exceptions import JSONDecodeError as json_error1
from json.decoder import JSONDecodeError as json_error2


class CustomError(Exception): pass

class DataBaseError(Exception): pass

class OnetimeError(Exception): pass

class CfClearanceError(Exception): pass

class MailTimedOut(Exception): pass

def have_json(func):
    def wrapper(*args, **kwargs):
        response = func(*args, **kwargs)
        try:
            response.json()
        except (json_error1, json_error2):
            error_msg = response.text[:350].replace("\n", " ")
            if "Just a moment..." in error_msg:
                raise CfClearanceError(f'Wrong cf-clearance')

            raise Exception(f'bad json response: {error_msg}')

        return response
    return wrapper

class AccountBanned(Exception): pass


class Twitter():
    def __init__(self, twitter_token: str, browser:Browser):
        self.twitter_token=twitter_token,    
        self.browser = browser
        self.twitter_session = self.browser.get_new_session()
        self.twitter_session.headers.update({
            "Origin": "https://x.com",
            "Referer": "https://x.com/",
            "X-Twitter-Active-User": "yes",
            "X-Twitter-Auth-Type": "OAuth2Session",
            "X-Twitter-Client-Language": "en",
            "Authorization": "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs=1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA",
            "Priority": "u=1, i",
            "Sec-Ch-Ua": '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        })

        self.twitter_session.cookies.update({
            "auth_token": twitter_token
        })

        self.account_info = {}
        self.possible_actions = {
            "like": self.like,
            "repost": self.repost,
            "follow": self.follow,
            "tweet": self.tweet,
        }

        self.xpff = XPFFHeaderGenerator(user_agent=self.twitter_session.headers["User-Agent"])
        self.transaction = None


    def complete_actions(self, actions: dict, **kwargs):
        for twitter_action in actions["actions"]:
            self.possible_actions[twitter_action["name"]](**twitter_action["params"], **kwargs)
            if twitter_action != actions["actions"][-1]:
                sleep(uniform(3, 8))


    @have_json
    def send_formatted_request(self, **kwargs):
        kwargs["method"] = kwargs["method"].upper()

        if kwargs.get("headers") is None:
            kwargs["headers"] = {}

        kwargs["headers"]["X-Client-Transaction-Id"] = self.transaction.generate_transaction_id(
            method=kwargs["method"],
            path=urlparse(kwargs["url"]).path
        )
        if self.twitter_session.cookies.get("guest_id"):
            kwargs["headers"]["X-Xp-Forwarded-For"] = self.xpff.generate_xpff(guest_id=self.twitter_session.cookies["guest_id"])

        return self.twitter_session.execute_request(**kwargs)


    def prepare_account(self):
        home_html = self.login()
        if home_html:
            self.transaction = TransactionGenerator(home_html, self.twitter_session.proxies)


    def login(self):
        if self.account_info:
            return

        elif not self.twitter_token:
            logger.error(f'[-] Twitter | No twitter token provided to connect')
            return False

        r = self.twitter_session.get(
            url="https://x.com/home?mx=2",
            headers={"Authorization": None}
        )
        if r.status_code not in range(200, 300):
            r = self.twitter_session.get(
                url="https://x.com/home/",
                headers={"Authorization": None}
            )

        csrf_token = parse_cookies("; ".join(r.headers["Set-Cookie"]), "ct0")
        if csrf_token:
            self.twitter_session.headers["X-Csrf-Token"] = csrf_token

        if self.twitter_session.cookies.get("guest_id"):
            for new_cookie_name in ["guest_id_ads", "guest_id_marketing"]:
                self.twitter_session.cookies[new_cookie_name] = self.twitter_session.cookies["guest_id"]

        soup = BeautifulSoup(r.text, "lxml")
        for script in soup.findAll('script'):
            if "window.__INITIAL_STATE__" in script.text:
                twitter_json = loads(script.text[:script.text.find(";window.__META_DATA__")].removeprefix("window.__INITIAL_STATE__="))
                accounts_list = list(twitter_json["entities"]["users"]["entities"].values())
                if accounts_list:
                    self.account_info = accounts_list[0]
                else:
                    break

        if not self.account_info:
            logger.error(f'[-] Twitter | Bad twitter token {self.twitter_token}')
            return None

        # for x-client-id
        migration_url = soup.select_one("meta[http-equiv='refresh']")
        migration_redirection_url = re.search(MIGRATION_REGEX, str(migration_url)) or re.search(MIGRATION_REGEX, str(r.content))
        if migration_redirection_url:
            r = self.twitter_session.get(
                url=migration_redirection_url.group(0),
                headers={"Authorization": None}
            )
            soup = BeautifulSoup(r.content, 'lxml')

        migration_form = soup.select_one("form[name='f']") or soup.select_one(f"form[action='https://x.com/x/migrate']")
        if migration_form:
            r = self.twitter_session.execute_request(
                method=migration_form.attrs.get("method", "POST"),
                url=migration_form.attrs.get("action", 'https://x.com/x/migrate'),
                data={
                    input_field.get("name"): input_field.get("value")
                    for input_field in migration_form.select("input")
                },
                headers={"Authorization": None}
            )
            soup = BeautifulSoup(r.content, 'lxml')

        return soup


    def authorize(self):
        auth_link = self.browser.camp_get_twitter_auth_link()
        r = self.send_formatted_request(
            method="GET",
            url=auth_link.replace("https://x.com/i/oauth2/authorize", "https://x.com/i/api/2/oauth2/authorize"),
        )
        auth_data = r.json()
        if auth_data.get("auth_code") is None:
            raise Exception(f"Twitter Authorization failed: {auth_data}")

        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/2/oauth2/authorize",
            params={
                "approval": True,
                "code": auth_data["auth_code"],
            },
        )
        if r.json().get("redirect_uri") is None:
            raise Exception(f'Bad response in second twitter authorize: {get_response_error_reason(r.json())}')

        r = self.browser.session.get(r.json()["redirect_uri"])
        if r.headers.get("Location"):
            r = self.browser.session.get(r.headers["Location"])
            if r.url.startswith("https://loyalty.campnetwork.xyz/api/twitter/auth/connect?code"):
                if "MAXIMUM_ACCOUNT_LINKED" in r.text:
                    self.browser.camp_verify_twitter(link_data=parse_qs(r.text)["accountLinkData"][0])

                elif r.text == '{"message":"Too many requests, please try again later."}':
                    logger.warning(f'[-] Camp | Failed to connect twitter: Too many requests')
                    sleep(randint(3, 10))
                    return self.authorize()

                return True

        raise Exception(f'Failed to connect twitter: {r.text or r.url}')


    def like(self, tweet_id: str):
        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/graphql/lI07N6Otwv1PhnEgXILM7A/FavoriteTweet",
            json={
                "variables": {"tweet_id": tweet_id},
                "queryId": "lI07N6Otwv1PhnEgXILM7A"
            },
        )

        error_text = get_response_error_reason(r.json())
        if (
                r.json() != {"data": {"favorite_tweet": "Done"}} and
                "has already favorited tweet" not in error_text
        ):
            raise Exception(f'Failed to like tweet: {error_text}')


    def repost(self, tweet_id: str):
        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/graphql/ojPdsZsimiJrUGLR1sjUtA/CreateRetweet",
            json={
                "variables": {
                    "tweet_id": tweet_id,
                    "dark_request": False
                },
                "queryId": "ojPdsZsimiJrUGLR1sjUtA"
            },
        )
        error_text = get_response_error_reason(r.json())
        if (
                not r.json().get("data", {}).get("create_retweet", {}).get("retweet_results", {}).get("result", {}).get("rest_id") and
                "You have already retweeted this Tweet" not in error_text
        ):
            raise Exception(f'Failed to repost tweet: {error_text}')


    def follow(self, username: str):
        user_id = self.get_user_id(username)
        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/1.1/friendships/create.json",
            params={
                **FOLLOW_FEATURES,
                'user_id': user_id,
            },
            headers={"Referer": f"https://x.com/{username}"}
        )
        if not r.json().get("id"):
            error_text = get_response_error_reason(r.json())
            if "Your account is suspended" in error_text:
                self.account_info.clear()
                raise AccountBanned(f'Twitter account banned')
            elif "You are unable to follow more people at this time" in error_text:
                self.account_info.clear()
                raise AccountBanned(f'Twitter account follow limit')

            raise Exception(f'Failed to follow @{username}: {error_text}')

        return True


    def tweet(self, tweet_text: str):
        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/graphql/DM2Ap9n3_LGeXehtiljvww/CreateTweet",
            json={
                "variables": {
                    "tweet_text": tweet_text,
                    "dark_request": False,
                    "media": {"media_entities": [], "possibly_sensitive": False},
                    "semantic_annotation_ids": [],
                    "disallowed_reply_options": None
                },
                "features": TWEET_FEATURES,
                "queryId": "DM2Ap9n3_LGeXehtiljvww"
            },
        )
        if not r.json().get("data", {}).get("create_tweet", {}).get("tweet_results", {}).get("result", {}).get("rest_id"):
            error_text = get_response_error_reason(r.json())
            post_id = None
            if error_text == "Status is a duplicate. (187)":
                post_id = self.find_user_tweet(user_id=self.account_info["id_str"], tweet_text=tweet_text)

            elif error_text == "Could not authenticate you" or "Your account is suspended" in error_text:
                self.account_info.clear()
                raise AccountBanned(f'Twitter account banned')

            if not post_id:
                raise Exception(f'Failed to post tweet: {error_text}')

        else:
            post_id = r.json()["data"]["create_tweet"]["tweet_results"]["result"]["rest_id"]

        tweet_link = f"https://x.com/{self.account_info['screen_name']}/status/{post_id}"
        logger.debug(f'[+] Twitter | Post tweet {tweet_link}')
        return post_id


    def reply(self, reply_to_tweet_id, text, exclude_reply_user_ids=[]):
        r = self.send_formatted_request(
            method="POST",
            url="https://x.com/i/api/graphql/zR1cQ4Y_-6Bmc76d4Chn5Q/CreateTweet",
            json={
                "variables": {
                    "tweet_text": text,
                    "reply": {
                        "in_reply_to_tweet_id": reply_to_tweet_id,
                        "exclude_reply_user_ids":[]
                    },
                    "dark_request": False,
                    "media": {"media_entities": [], "possibly_sensitive": False},
                    "semantic_annotation_ids": [],
                    "disallowed_reply_options": None,
                },
                'features': REPLY_TWEET_FEATURES,
  
                "queryId": "zR1cQ4Y_-6Bmc76d4Chn5Q"
            },
        )
        if not r.json().get("data", {}).get("create_tweet", {}).get("tweet_results", {}).get("result", {}).get("rest_id"):
            reply_id = None
            error_text = get_response_error_reason(r.json())

            if error_text == "Status is a duplicate. (187)":
                reply_id = self.find_user_tweet(user_id=self.account_info["id_str"], tweet_text=text)

            elif error_text == "Could not authenticate you" or "Your account is suspended" in error_text:
                self.account_info.clear()
                raise AccountBanned(f'Twitter account banned')

            if not reply_id:
                raise Exception(f'Failed to post tweet: {error_text}')
            
            raise Exception(f'Failed to reply to tweet: {error_text}')
        
        else:
            reply_id = r.json()["data"]["create_tweet"]["tweet_results"]["result"]["rest_id"]
        
        tweet_link = f"https://x.com/{self.account_info['screen_name']}/status/{reply_id}"
        logger.debug(f'[+] Twitter | Reply tweet {tweet_link}')

        return reply_id


    def get_user_id(self, username: str):
        r = self.send_formatted_request(
            method="GET",
            url="https://x.com/i/api/graphql/1sAf0uU4-B2ZLJGUX5O7LQ/ProfileSpotlightsQuery",
            params={'variables': f'{{"screen_name":"{username}"}}'},
        )
        if not r.json().get("data", {}).get("user_result_by_screen_name", {}).get("result", {}).get("rest_id"):
            error_text = get_response_error_reason(r.json())
            if error_text == "{'data': {}}":
                raise OnetimeError(f'Not found user @{username} to follow')

            elif error_text == "Could not authenticate you":
                self.account_info.clear()
                raise AccountBanned(f'Twitter account banned')

            else:
                raise Exception(f'Failed to get @{username} id: {error_text}')

        return r.json()["data"]["user_result_by_screen_name"]["result"]["rest_id"]



    def get_user_tweets(self, user_id: str):
        r = self.send_formatted_request(
            method="GET",
            url="https://x.com/i/api/graphql/qRZZ3tIWQobwfvBFTnToOA/UserTweets",
            params={
                "variables": dumps({
                    "userId": user_id,
                    "count": 20,
                    "includePromotedContent": True,
                    "withQuickPromoteEligibilityTweetFields": True,
                    "withVoice": True
                }, separators=(',', ":")),
                **GET_TWEETS_FEATURES
            },
        )
        instruction = next(
            (
                inst for inst in r.json()["data"]["user"]["result"]["timeline"]["timeline"]["instructions"]
                if inst.get("type") == "TimelineAddEntries"
            ), None
        )
        if not instruction: return []

        return [
            item["content"]["itemContent"]["tweet_results"]["result"]["legacy"] for item in instruction["entries"]
            if item["content"].get("itemContent")
        ]



    def find_user_tweet(self, user_id: str, tweet_text: str):
        tweets = self.get_user_tweets(user_id)

        return next(
            (
                tweet["id_str"] for tweet in tweets
                if (
                    tweet["full_text"] == tweet_text
                    or tweet_text in [url["expanded_url"] for url in tweet["entities"]["urls"]]
            )
            ), None
        )
