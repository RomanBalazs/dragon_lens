"""Explicit test-subprocess boundary, never packaged in a user executable."""
from dragonlens import credentials
import requests
credentials.read_key=lambda *a,**kw:''
def forbidden(*a,**kw):raise RuntimeError('Real credentials or live HTTP forbidden in offline verification')
credentials._api=forbidden
credentials.save_key=forbidden
credentials.delete_key=forbidden
requests.sessions.Session.request=forbidden
