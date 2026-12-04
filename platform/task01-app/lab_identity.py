"""Use the open course portal for course JupyterLab identity."""

import os

from jupyter_server.auth import IdentityProvider, User
from jupyter_server.auth.decorator import allow_unauthenticated
from jupyter_server.base.handlers import JupyterHandler
from tornado.httpclient import AsyncHTTPClient, HTTPClientError, HTTPRequest



class CourseLoginHandler(JupyterHandler):
    @allow_unauthenticated
    def get(self):
        self.redirect('/courses')


class CourseIdentity(IdentityProvider):
    @property
    def logout_available(self):
        return False

    async def get_user(self, handler):
        # The standard header token remains available to the local lab supervisor.
        if handler.request.headers.get('Authorization'):
            user = await self.get_user_token(handler)
            handler._token_authenticated = user is not None
            return user
        request = HTTPRequest(
            os.environ['EDGE_LAB_PORTAL_URL'] + '/courses/session',
            connect_timeout=1, request_timeout=2, follow_redirects=False,
        )
        try:
            result = await AsyncHTTPClient().fetch(request, raise_error=False)
        except (HTTPClientError, OSError):
            return None
        return User(username='course-user', name='实训用户') if result.code == 204 else None
