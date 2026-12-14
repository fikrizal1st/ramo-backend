import jmespath

from typing import Any, Dict, Iterator
from requests import Session, Response
from loguru import logger
from typing import Optional
from datetime import datetime
from tiktokcomment.typing import Comments, Comment

class TiktokComment:
    BASE_URL: str = 'https://www.tiktok.com'
    API_URL: str = '%s/api' % BASE_URL

    def __init__(
        self: 'TiktokComment'
    ) -> None:
        self.__session: Session = Session()
    
    def __parse_comment(
        self: 'TiktokComment',
        data: Dict[str, Any]
    ) -> Comment:
        data: Dict[str, Any] = jmespath.search(
            """
            {
                comment_id: cid,
                username: user.unique_id,
                nickname: user.nickname,
                comment: text,
                like_count: digg_count,
                create_time: create_time,
                avatar: user.avatar_thumb.url_list[0],
                total_reply: reply_comment_total
            }
            """ ,
            data
        )
        data['like_count'] = data.get('like_count') or 0
    
        comment: Comment = Comment(
            **data,
            replies=list(
                self.get_all_replies(data.get('comment_id'))
            ) if data.get('total_reply') else []
        )

        logger.info('%s - %s : %s' % (
                comment.create_time,
                comment.username, 
                comment.comment
            )
        )

        return comment

    def get_all_replies(
        self: 'TiktokComment',
        comment_id: str
    ) -> Iterator[Comment]:
        page: int = 1
        while True:
            if(
                not (replies := self.get_replies(
                    comment_id=comment_id,
                    page=page
                ))
            ): break
            for reply in replies:
                yield reply
            
            page += 1

    def get_replies(
        self: 'TiktokComment',
        comment_id: str,
        size: Optional[int] = 50,
        page: Optional[int] = 1
    ):
        response: Response = self.__session.get(
            '%s/comment/list/reply/' % self.API_URL,
            params={
                'aid': 1988,
                'comment_id': comment_id,
                'item_id': self.aweme_id,
                'count': size,
                'cursor': (page - 1) * size
            }
        )

        return [
            self.__parse_comment(
                comment
            ) for comment in response.json().pop('comments')
        ]
    
    def get_all_comments(
        self: 'TiktokComment',
        aweme_id: str
    ) -> Comments:
        page: int = 1
        data: Comments = self.get_comments(
            aweme_id=aweme_id,
            page=page   
        )
        while(True):
            page += 1
            
            comments: Comments = self.get_comments(
                aweme_id=aweme_id,
                page=page
            )
            if(not comments.has_more): break

            data.comments.extend(
                comments.comments
            )

        return data

    def get_comments(
        self: 'TiktokComment',
        aweme_id: str,
        size: Optional[int] = 50,
        page: Optional[int] = 1
    ) -> Comments:
        self.aweme_id: str = aweme_id

        response: Response = self.__session.get(
            '%s/comment/list/' % self.API_URL,
            params={
                'aid': 1988,
                'aweme_id': aweme_id,
                'count': size,
                'cursor': (page - 1) * size
            }
        )

        try:
            resp_json = response.json()
        except Exception as e:
            logger.error(f"Failed to parse JSON: {e}\nResponse text: {response.text}")
            raise

        # Log response for debugging
        logger.debug(f"TikTok API response: {resp_json}")

        # Defensive: check if 'comments' key exists and is a list
        comments_data = resp_json.get('comments')
        if not isinstance(comments_data, list):
            logger.error(f"No 'comments' key in response or not a list. Response: {resp_json}")
            comments_data = []

        # Defensive: jmespath may fail if structure is not as expected
        try:
            data: Dict[str, Any] = jmespath.search(    
                """
                {
                    caption: comments[0].share_info.title,
                    video_url: comments[0].share_info.url,
                    comments: comments,
                    has_more: has_more
                }
                """,
                resp_json
            )
        except Exception as e:
            logger.error(f"JMESPath search failed: {e}\nResponse: {resp_json}")
            data = {
                'caption': '',
                'video_url': '',
                'comments': comments_data,
                'has_more': resp_json.get('has_more', 0)
            }

        # Pastikan hanya iterasi pada list dan skip jika None
        comments_list = data.pop('comments')
        if not isinstance(comments_list, list):
            comments_list = []

        return Comments(
            comments=[
                self.__parse_comment(comment)
                for comment in comments_list if comment is not None
            ],
            **data,
        )
    
    def __call__(
        self: 'TiktokComment',
        aweme_id: str
    ) -> Comments:
        return self.get_all_comments(
            aweme_id=aweme_id
        )
