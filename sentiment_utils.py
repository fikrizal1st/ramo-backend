from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

analyzer = SentimentIntensityAnalyzer()

def add_sentiment_recursive(comment):
    comment = dict(comment)
    comment_text = comment.get('comment', '')
    scores = analyzer.polarity_scores(comment_text)
    compound = scores['compound']
    if compound >= 0.05:
        label = 'positive'
    elif compound <= -0.05:
        label = 'negative'
    else:
        label = 'neutral'
    comment['sentiment'] = {
        'compound': compound,
        'pos': scores['pos'],
        'neu': scores['neu'],
        'neg': scores['neg'],
        'label': label
    }
    if 'replies' in comment and isinstance(comment['replies'], list):
        comment['replies'] = [add_sentiment_recursive(r) for r in comment['replies']]
    return comment
