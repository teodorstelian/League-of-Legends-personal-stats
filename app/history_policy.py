RANKED_QUEUES = (420, 440)
NORMAL_QUEUES = (400, 430, 480, 490)
TRACKED_QUEUES = RANKED_QUEUES + NORMAL_QUEUES + (450, 2400)
QUEUES = {'all': RANKED_QUEUES, 'solo': (420,), 'flex': (440,), 'normal': NORMAL_QUEUES,
          'draft': (400,), 'swiftplay': (480,),
          'aram': (450,), 'mayhem': (2400,), 'any': TRACKED_QUEUES}
MIN_DURATION = 180


def eligible_summary(match):
    return match.get('queue') in TRACKED_QUEUES and match.get('duration', 0) >= MIN_DURATION and not match.get('remake', False)


def eligible_info(info):
    return (info.get('queueId') in TRACKED_QUEUES and info.get('gameDuration', 0) >= MIN_DURATION
            and not any(p.get('gameEndedInEarlySurrender') for p in info.get('participants', [])))
