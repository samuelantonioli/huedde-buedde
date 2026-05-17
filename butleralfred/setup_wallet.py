from utils import *

run(f"""
open -n -a "Google Chrome" --args --profile-directory="{config.profile}" --proxy-server="socks5://127.0.0.1:1080" --user-agent="{item.user_agent}"
""")

open_browser(profile_name, socks_proxy, user_agent)
script("""
c1
t1 gffhg
""")

from utils import *
path("setup_wallet")
open_browser(item.profile_name, config.socks_proxy, item.user_agent)
c(1)
t(2, "asd")
