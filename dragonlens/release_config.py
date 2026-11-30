"""Fixed public release identity. No credentials or caller-supplied repository."""
from .version import VERSION
REPOSITORY='RomanBalazs/dragon_lens'
REPOSITORY_URL='https://github.com/'+REPOSITORY
PROFILE_URL='https://github.com/RomanBalazs'
RELEASES_URL=REPOSITORY_URL+'/releases'
RELEASES_API='https://api.github.com/repos/'+REPOSITORY+'/releases'
ORIGIN=REPOSITORY_URL+'.git'
ISSUES_URL=REPOSITORY_URL+'/issues'
WEBSITE='https://dragon989.hu/'
SUPPORT_URL='https://revolut.me/balzstl0y'
PLATFORM='Windows-x64'
PRODUCT='Dragon989.DragonLens'
CHANNEL='beta' if '-beta' in VERSION else 'stable'
