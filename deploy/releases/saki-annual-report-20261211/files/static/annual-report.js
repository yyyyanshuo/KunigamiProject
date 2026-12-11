/* Annual report: 10 pages with previous/next navigation, laid out as a personal
 * exhibition. A page with a painting (from annual-report-art.js) fits on one
 * screen with the painting behind it; pages without one still use the basic
 * data layout. Every value from the report (names, excerpts, keywords) is escaped.
 */
(function () {
  var config = window.SakiAnnualReport || {};
  var lang = ['zh-CN', 'ja', 'en'].indexOf(config.lang) >= 0 ? config.lang : 'en';

  var T = {
    'zh-CN': {
      prev: '上一页', next: '下一页', done: '回到{brand}', loadFailed: '年度报告暂时无法加载，请稍后再试。',
      save: '保存图片', saving: '正在生成图片…', saveHint: '长按图片也可以存到相册', download: '下载', shareImage: '分享', close: '关闭',
      saveFailed: '这台设备暂时无法生成图片，可以直接截图保存。', savedAlt: '第 {n} 页的图片', fileName: '{brand}{year}年度报告-{n}',
      coverTitle: '{year} 年度报告', exhibition: '{name}的个人画展', exhibitionAnon: '你的个人画展',
      workQuote: '《{w}》', coverWork: '{brand}·{year}', after: '致敬 {work}', medium: '材质',
      vanGogh: '梵高《盛开的杏花》，1890', monet: '莫奈《睡莲池上的桥》，1899', seurat: '修拉与点彩派',
      coverMedium: '{m} 条消息、{c} 位角色、{d} 个日夜', socialMedium: '{g} 条群聊消息、{p} 条朋友圈',
      bridgeNote: '画中的桥换成了江南的石拱桥。',
      monetSunrise: '莫奈《日出·印象》，1872', vanGoghSunflowers: '梵高《向日葵》，1888', monetHaystacks: '莫奈《干草堆》系列，1890–1891',
      vanGoghStarry: '梵高《星月夜》，1889', munchScream: '蒙克《呐喊》，1893', vanGoghIrises: '梵高《鸢尾花》，1889', vanGoghCafe: '梵高《夜晚露天咖啡座》，1888',
      sunriseNote: '海上的 {n} 条小船，是今年和你聊过的 {n} 位角色。',
      sunflowersNote: '最大的 {n} 朵，是你最常聊的 {n} 位。', sunflowersNoteOne: '最大的那一朵，是你最常聊的人。',
      haystacksNote: '{n} 座草垛，是当过月度主角的 {n} 位角色。', haystacksNoteOne: '只有一座草垛：这一年的月度主角都是同一位。',
      starryNote: '最亮的 {n} 颗星，是今年的 {n} 个奖项。', starryNoteOne: '最亮的那颗星，是今年的奖项。',
      screamNote: '熬到 {time} 的那一晚，天空大概就是这个颜色。', irisesNote: '那朵白色的，是你最常说的「{p}」。',
      cafeNote: '天上的 {n} 颗星，是 {n} 通接通的电话。', posterHead: '{brand}美术馆 · {year} 年度个展', ticket: '入场券', ticketNo: 'No. {year}',
      updated: '数据更新于 {time}，每晚自动更新', finalNote: '这是 {year} 年的完整记录',
      meetTitle: '这一年的相遇', joinedDays: '来到{brand}的天数', met: '相遇的角色', people: '位',
      newMet: '其中今年新认识 {n} 位', newMetLabel: '今年新认识', messages: '累计消息', activeDays: '有对话的日子', streak: '最长连续聊天',
      firstMessage: '今年的第一句话', firstTo: '{date} {time}，发给 {name}',
      topTitle: '年度主角', topSub: '这一年，你最常想起的人', msgs: '{n} 条消息', share: '占私聊 {p}', daysTogether: '{n} 天有对话',
      monthTitle: '每个月的主角', monthChanges: '这一年，主角换了 {n} 次', notYet: '那时还未相遇',
      awardTitle: '角色奖项', awardEmpty: '奖项还在等更多故事',
      award_days_together: '细水长流', award_days_together_d: '你们在 {value} 个日子里说过话',
      award_reunion: '久别重逢', award_reunion_d: '隔了 {value} 天，{to} 又重新聊起来',
      award_night_owl: '深夜知己', award_night_owl_d: '23 点到 5 点之间聊了 {value} 条',
      award_morning: '晨间陪伴', award_morning_d: '早上 6 点到 10 点聊了 {value} 条',
      award_wordy: '长篇大论', award_wordy_d: '平均每条回复 {value} 个字',
      timeTitle: '你的聊天时间', peakHour: '你最常在 {h} 点打开对话框', busiest: '最热闹的一天',
      busiestDetail: '{n} 条消息，聊得最多的是 {name}', latest: '最晚的一次聊天', latestDetail: '{date} {time}，和 {name}',
      calendar: '全年日历',
      wordsTitle: '你的年度关键词', keywordsPending: '关键词会在今晚的更新后出现', phrase: '你最常说的一句话',
      phraseCount: '说了 {n} 次', sticker: '最常用的表情包', stickerCount: '发了 {n} 次', typed: '今年你一共打了 {n} 个字',
      moreTitle: '不只是文字', generous: '最慷慨的人', generousDetail: '给你转了 {n} 笔', received: '你收到的转账',
      sent: '你转出的', largest: '最大的一笔：{amount}，来自 {name}', calls: '电话', callsDetail: '接通 {n} 通，共 {d}',
      callTop: '通话最多的是 {name}（{n} 通）', callLongest: '最长的一通：{d}，和 {name}', voice: '语音消息', voiceDetail: '你发了 {n} 条',
      tickledBy: '最常拍你的人', tickledDetail: '拍了你 {n} 次', userTickled: '你最常拍的人', userTickledDetail: '你拍了 {n} 次',
      socialTitle: '热闹的日常', groups: '群聊', topGroup: '最热闹的群：{name}（{n} 条）', chatterbox: '群聊话痨：{name}（{n} 条）',
      bestPair: '最佳搭档：{a} 和 {b}（接话 {n} 次）', moments: '朋友圈', momentPosts: '你发了 {u} 条，角色们发了 {c} 条',
      topPoster: '朋友圈劳模：{name}（{n} 条）', topLiker: '最常给你点赞：{name}（{n} 次）', topCommenter: '评论区常客：{name}（{n} 条）',
      popular: '最热门的一条', popularDetail: '{likes} 个赞 · {comments} 条评论', you: '你', socialEmpty: '今年还没有群聊和朋友圈的故事',
      summaryTitle: '你的 {year}', personaLabel: '年度类型', summaryTop: '年度主角', summaryMessages: '交换的消息',
      summaryDays: '相伴的日子', summaryHour: '专属聊天时刻', summaryWord: '年度关键词',
      emptyPage: '今年这里还是空白，明年一起填满吧',
      hm: '{h} 小时 {m} 分', m: '{m} 分钟',
      persona_devoted: '长情守候者', persona_devoted_d: '你的心事，大多说给了同一个人。',
      persona_collector: '群星收藏家', persona_collector_d: '你的世界里住着许多不同的人。',
      persona_night: '午夜来信人', persona_night_d: '夜深的时候，你最想说话。',
      persona_early_bird: '晨光同行者', persona_early_bird_d: '新的一天，总是从一句早安开始。',
      persona_caller: '电话粥大师', persona_caller_d: '比起打字，你更想听见声音。',
      persona_social: '社交中心', persona_social_d: '群聊因为你才热闹起来。',
      persona_moments: '朋友圈观察家', persona_moments_d: '大家的日常，你都认真看过。',
      persona_time_traveler: '跨越时差的人', persona_time_traveler_d: '你的朋友散落在不同的时区。',
      persona_memory_keeper: '记忆收藏家', persona_memory_keeper_d: '重要的事，你都好好记下来了。',
      persona_everyday: '日常记录者', persona_everyday_d: '平凡的每一天，也值得被记住。',
      persona_newcomer: '初来乍到', persona_newcomer_d: '故事才刚刚开始。'
    },
    ja: {
      prev: '前へ', next: '次へ', done: '{brand}に戻る', loadFailed: '年間レポートを読み込めませんでした。しばらくしてからもう一度お試しください。',
      save: '画像を保存', saving: '画像を作成しています…', saveHint: '画像を長押ししても保存できます', download: 'ダウンロード', shareImage: '共有', close: '閉じる',
      saveFailed: 'この端末では画像を作成できませんでした。スクリーンショットで保存してください。', savedAlt: '{n} ページ目の画像', fileName: '{brand}{year}年間レポート-{n}',
      coverTitle: '{year} 年間レポート', exhibition: '{name}さんの個展', exhibitionAnon: 'あなたの個展',
      workQuote: '『{w}』', coverWork: '{brand}・{year}', after: 'オマージュ：{work}', medium: '素材',
      vanGogh: 'ゴッホ『花咲くアーモンドの木の枝』1890年', monet: 'モネ『睡蓮の池と日本の橋』1899年', seurat: 'スーラと点描派',
      coverMedium: 'メッセージ {m} 件、キャラクター {c} 人、{d} 日', socialMedium: 'グループメッセージ {g} 件、タイムライン投稿 {p} 件',
      bridgeNote: '橋は江南の石造りの太鼓橋に描き替えています。',
      monetSunrise: 'モネ『印象・日の出』1872年', vanGoghSunflowers: 'ゴッホ『ひまわり』1888年', monetHaystacks: 'モネ『積みわら』連作、1890–91年',
      vanGoghStarry: 'ゴッホ『星月夜』1889年', munchScream: 'ムンク『叫び』1893年', vanGoghIrises: 'ゴッホ『アイリス』1889年', vanGoghCafe: 'ゴッホ『夜のカフェテラス』1888年',
      sunriseNote: '海に浮かぶ {n} そうの小舟は、今年話した {n} 人のキャラクター。',
      sunflowersNote: 'いちばん大きな {n} 輪は、いちばんよく話した {n} 人。', sunflowersNoteOne: 'いちばん大きな一輪は、いちばんよく話した人。',
      haystacksNote: '{n} つの積みわらは、月の主役になった {n} 人。', haystacksNoteOne: '積みわらは一つだけ。どの月も、主役は同じ人でした。',
      starryNote: 'いちばん明るい {n} つの星は、今年の {n} つの賞。', starryNoteOne: 'いちばん明るい星は、今年の賞。',
      screamNote: '{time} まで起きていた夜、空はきっとこんな色。', irisesNote: '白い一輪は、いちばんよく言った「{p}」。',
      cafeNote: '空の {n} つの星は、つながった {n} 回の通話。', posterHead: '{brand}美術館 · {year} 年間個展', ticket: '入場券', ticketNo: 'No. {year}',
      updated: '{time} 時点のデータ・毎晩自動更新', finalNote: '{year}年の完全な記録です',
      meetTitle: 'この一年の出会い', joinedDays: '{brand}に来て何日目', met: '出会ったキャラクター', people: '人',
      newMet: 'うち今年はじめて出会ったのは {n} 人', newMetLabel: '今年はじめて', messages: 'メッセージ総数', activeDays: '会話した日', streak: '最長連続日数',
      firstMessage: '今年はじめての一言', firstTo: '{date} {time}、{name} へ',
      topTitle: '今年の主役', topSub: 'この一年、いちばん想っていた人', msgs: '{n} 件', share: '個別チャットの {p}', daysTogether: '{n} 日間 会話',
      monthTitle: '月ごとの主役', monthChanges: '主役は {n} 回入れ替わりました', notYet: 'まだ出会う前',
      awardTitle: 'キャラクター賞', awardEmpty: 'もう少し物語が増えたら、賞が決まります',
      award_days_together: 'こつこつ賞', award_days_together_d: '{value} 日間、言葉を交わしました',
      award_reunion: '再会賞', award_reunion_d: '{value} 日ぶりに、{to} にまた話し始めました',
      award_night_owl: '夜更かし賞', award_night_owl_d: '23時〜5時に {value} 件',
      award_morning: 'おはよう賞', award_morning_d: '6時〜10時に {value} 件',
      award_wordy: '長文賞', award_wordy_d: '返信は平均 {value} 文字',
      timeTitle: 'あなたのチャット時間', peakHour: 'いちばん多いのは {h} 時台', busiest: 'いちばんにぎやかな日',
      busiestDetail: '{n} 件・いちばん話したのは {name}', latest: 'いちばん遅い時間の会話', latestDetail: '{date} {time}、{name} と',
      calendar: '年間カレンダー',
      wordsTitle: '今年のキーワード', keywordsPending: 'キーワードは今夜の更新後に表示されます', phrase: 'いちばんよく言った言葉',
      phraseCount: '{n} 回', sticker: 'いちばん使ったスタンプ', stickerCount: '{n} 回', typed: '今年は合計 {n} 文字を入力しました',
      moreTitle: '言葉だけじゃない', generous: 'いちばん気前のいい人', generousDetail: '{n} 回送金してくれました', received: '受け取った送金',
      sent: '送った送金', largest: '最高額：{amount}（{name} から）', calls: '通話', callsDetail: '{n} 回つながり、合計 {d}',
      callTop: 'いちばん通話したのは {name}（{n} 回）', callLongest: '最長の通話：{d}（{name}）', voice: 'ボイスメッセージ', voiceDetail: '{n} 件送りました',
      tickledBy: 'いちばんつついてきた人', tickledDetail: '{n} 回', userTickled: 'あなたがいちばんつついた人', userTickledDetail: '{n} 回',
      socialTitle: 'にぎやかな毎日', groups: 'グループ', topGroup: 'いちばんにぎやかなグループ：{name}（{n} 件）', chatterbox: 'おしゃべり大賞：{name}（{n} 件）',
      bestPair: '名コンビ：{a} と {b}（{n} 回）', moments: 'タイムライン', momentPosts: 'あなた {u} 件・キャラクター {c} 件',
      topPoster: '投稿王：{name}（{n} 件）', topLiker: 'いちばんいいねをくれた人：{name}（{n} 回）', topCommenter: 'コメント常連：{name}（{n} 件）',
      popular: 'いちばん人気の投稿', popularDetail: 'いいね {likes} · コメント {comments}', you: 'あなた', socialEmpty: '今年はまだグループやタイムラインの物語がありません',
      summaryTitle: 'あなたの {year}', personaLabel: '今年のタイプ', summaryTop: '今年の主役', summaryMessages: 'メッセージ',
      summaryDays: '一緒に過ごした日', summaryHour: 'いつもの時間', summaryWord: '今年のキーワード',
      emptyPage: '今年はまだ空白です。来年いっしょに埋めましょう',
      hm: '{h}時間{m}分', m: '{m}分',
      persona_devoted: '一途な守り人', persona_devoted_d: '大切な話は、いつも同じ人に。',
      persona_collector: '星々のコレクター', persona_collector_d: 'あなたの世界には、たくさんの人がいます。',
      persona_night: '真夜中の文通相手', persona_night_d: '夜が深くなるほど、話したくなる。',
      persona_early_bird: '朝焼けの同行者', persona_early_bird_d: '一日はいつも「おはよう」から。',
      persona_caller: '長電話マスター', persona_caller_d: '文字より、声が聞きたい。',
      persona_social: 'みんなの中心', persona_social_d: 'あなたがいると、グループがにぎやかに。',
      persona_moments: 'タイムラインの観察者', persona_moments_d: 'みんなの日常を、ちゃんと見ています。',
      persona_time_traveler: '時差を越える人', persona_time_traveler_d: '友だちはいろいろなタイムゾーンに。',
      persona_memory_keeper: '思い出の収集家', persona_memory_keeper_d: '大切なことは、ちゃんと残しています。',
      persona_everyday: '日々の記録者', persona_everyday_d: 'ありふれた毎日も、覚えておく価値がある。',
      persona_newcomer: 'はじめまして', persona_newcomer_d: '物語はまだ始まったばかり。'
    },
    en: {
      prev: 'Previous', next: 'Next', done: 'Back to {brand}', loadFailed: 'The year in review could not be loaded. Please try again later.',
      save: 'Save image', saving: 'Creating the image…', saveHint: 'You can also press and hold the image to save it', download: 'Download', shareImage: 'Share', close: 'Close',
      saveFailed: 'This device couldn’t create the image. You can take a screenshot instead.', savedAlt: 'Image of page {n}', fileName: '{brand}-{year}-year-in-review-{n}',
      coverTitle: '{year} Year in Review', exhibition: '{name}: A Solo Exhibition', exhibitionAnon: 'A Solo Exhibition',
      workQuote: '{w}', coverWork: '{brand}, {year}', after: 'After {work}', medium: 'Medium',
      vanGogh: 'Van Gogh, Almond Blossom, 1890', monet: 'Monet, Bridge over a Pond of Water Lilies, 1899', seurat: 'Seurat and the Pointillists',
      coverMedium: '{m} messages, {c} characters, {d} days', socialMedium: '{g} group messages, {p} Moments posts',
      bridgeNote: 'Here the bridge is a Jiangnan stone arch bridge.',
      monetSunrise: 'Monet, Impression, Sunrise, 1872', vanGoghSunflowers: 'Van Gogh, Sunflowers, 1888', monetHaystacks: 'Monet, the Haystacks series, 1890–91',
      vanGoghStarry: 'Van Gogh, The Starry Night, 1889', munchScream: 'Munch, The Scream, 1893', vanGoghIrises: 'Van Gogh, Irises, 1889', vanGoghCafe: 'Van Gogh, Café Terrace at Night, 1888',
      sunriseNote: '{n} boats for the {n} characters you talked to this year.', sunriseNoteOne: 'One boat for the one character you talked to this year.',
      sunflowersNote: 'The {n} largest blooms are the {n} you talked to most.', sunflowersNoteOne: 'The largest bloom is the one you talked to most.',
      haystacksNote: '{n} haystacks for the {n} characters who led a month.', haystacksNoteOne: 'Just one haystack: the same character led every month.',
      starryNote: 'The {n} brightest stars are this year’s {n} awards.', starryNoteOne: 'The brightest star is this year’s award.',
      screamNote: 'The sky the night you stayed up until {time}, probably.', irisesNote: 'The white iris is “{p}”, the line you said most.',
      cafeNote: '{n} stars for {n} connected calls.', cafeNoteOne: 'One star for one connected call.', posterHead: '{brand} Gallery · {year} Annual Exhibition', ticket: 'Admission', ticketNo: 'No. {year}',
      updated: 'Data as of {time}, refreshed every night', finalNote: 'Your complete {year}',
      meetTitle: 'This year’s encounters', joinedDays: 'Days on {brand}', met: 'Characters you talked to', people: '',
      newMet: '{n} of them new this year', newMetLabel: 'New this year', messages: 'Messages', activeDays: 'Days you chatted', streak: 'Longest streak',
      firstMessage: 'Your first message this year', firstTo: '{date} {time}, to {name}',
      topTitle: 'Your main characters', topSub: 'The ones you thought of most', msgs: '{n} messages', msgsOne: '{n} message', share: '{p} of 1:1 chats', daysTogether: '{n} days together', daysTogetherOne: '{n} day together',
      monthTitle: 'Month by month', monthChanges: 'The lead changed {n} times', monthChangesOne: 'The lead changed once', notYet: 'Not met yet',
      awardTitle: 'Character awards', awardEmpty: 'Awards are waiting for more stories',
      award_days_together: 'Slow and Steady', award_days_together_d: 'You talked on {value} different days',
      award_reunion: 'Reunion', award_reunion_d: 'After {value} days apart, you talked again on {to}',
      award_night_owl: 'Night Owl', award_night_owl_d: '{value} messages between 11 pm and 5 am',
      award_morning: 'Morning Company', award_morning_d: '{value} messages between 6 and 10 am',
      award_wordy: 'Storyteller', award_wordy_d: '{value} characters per reply on average',
      timeTitle: 'When you chat', peakHour: 'Your favorite hour: {h}:00', busiest: 'Busiest day',
      busiestDetail: '{n} messages, mostly with {name}', busiestDetailOne: '{n} message, with {name}', latest: 'Latest-night chat', latestDetail: '{date} {time}, with {name}',
      calendar: 'Your year',
      wordsTitle: 'Your words of the year', keywordsPending: 'Keywords will appear after tonight’s update', phrase: 'What you said most',
      phraseCount: '{n} times', phraseCountOne: '{n} time', sticker: 'Favorite sticker', stickerCount: '{n} times', stickerCountOne: '{n} time', typed: 'You typed {n} characters this year',
      moreTitle: 'More than words', generous: 'Most generous', generousDetail: '{n} transfers to you', generousDetailOne: '{n} transfer to you', received: 'Transfers received',
      sent: 'Transfers sent', largest: 'Largest: {amount}, from {name}', calls: 'Calls', callsDetail: '{n} connected, {d} in total',
      callTop: 'Most calls with {name} ({n})', callLongest: 'Longest call: {d}, with {name}', voice: 'Voice messages', voiceDetail: 'You sent {n}',
      tickledBy: 'Nudged you most', tickledDetail: '{n} nudges', tickledDetailOne: '{n} nudge', userTickled: 'You nudged most', userTickledDetail: '{n} nudges', userTickledDetailOne: '{n} nudge',
      socialTitle: 'The lively side', groups: 'Group chats', topGroup: 'Liveliest group: {name} ({n})', chatterbox: 'Chatterbox: {name} ({n})',
      bestPair: 'Best duo: {a} & {b} ({n} exchanges)', bestPairOne: 'Best duo: {a} & {b} ({n} exchange)', moments: 'Moments', momentPosts: 'You posted {u}, characters posted {c}',
      topPoster: 'Most active poster: {name} ({n})', topLiker: 'Liked your posts most: {name} ({n})', topCommenter: 'Top commenter: {name} ({n})',
      popular: 'Most popular post', popularDetail: '{likes} likes · {comments} comments', you: 'You', socialEmpty: 'No group or Moments stories this year yet',
      summaryTitle: 'Your {year}', personaLabel: 'Your type', summaryTop: 'Main character', summaryMessages: 'Messages',
      summaryDays: 'Days together', summaryHour: 'Your hour', summaryWord: 'Word of the year',
      emptyPage: 'Still blank this year. Let’s fill it next year.',
      hm: '{h} h {m} min', m: '{m} min',
      persona_devoted: 'The Devoted', persona_devoted_d: 'Most of your heart went to one person.',
      persona_collector: 'Star Collector', persona_collector_d: 'Your world is full of different people.',
      persona_night: 'Midnight Correspondent', persona_night_d: 'The later it gets, the more you want to talk.',
      persona_early_bird: 'Dawn Companion', persona_early_bird_d: 'Every day starts with a good morning.',
      persona_caller: 'Phone Marathoner', persona_caller_d: 'You’d rather hear a voice than read a line.',
      persona_social: 'Social Hub', persona_social_d: 'Group chats come alive with you.',
      persona_moments: 'Timeline Watcher', persona_moments_d: 'You never miss what everyone is up to.',
      persona_time_traveler: 'Time-Zone Traveler', persona_time_traveler_d: 'Your friends live across many time zones.',
      persona_memory_keeper: 'Memory Keeper', persona_memory_keeper_d: 'You keep the moments that matter.',
      persona_everyday: 'Everyday Chronicler', persona_everyday_d: 'Ordinary days are worth remembering too.',
      persona_newcomer: 'Newcomer', persona_newcomer_d: 'The story has just begun.'
    }
  }[lang];

  var brand = config.brand || 'Saki';
  function t(key, values) {
    var text = pick(key, values);
    return text.replace(/\{(\w+)\}/g, function (m, k) {
      return values && values[k] != null ? values[k] : (k === 'brand' ? brand : m);
    });
  }
  function pick(key, values) {
    var one = T[key + 'One'];
    if (one != null && values && values.n != null && String(values.n).replace(/<[^>]*>/g, '') === '1') return one;
    return T[key] == null ? key : T[key];
  }
  // Template text is escaped; values must already be safe HTML (esc, n, day, ...).
  function th(key, values) {
    return esc(pick(key, values)).replace(/\{(\w+)\}/g, function (m, k) {
      return values && values[k] != null ? values[k] : (k === 'brand' ? esc(brand) : m);
    });
  }
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  var number = new Intl.NumberFormat(lang);
  function n(value) { return esc(number.format(value || 0)); }
  function day(iso) {
    if (!iso) return '';
    var parts = iso.split('-').map(Number);
    return esc(new Intl.DateTimeFormat(lang, { month: 'long', day: 'numeric' }).format(new Date(parts[0], parts[1] - 1, parts[2])));
  }
  var monthFormat = new Intl.DateTimeFormat(lang, { month: 'short' });
  function monthLabel(month) { return monthFormat.format(new Date(2026, month - 1, 1)); }
  function percent(value) { return esc(new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 0 }).format(value || 0)); }
  function duration(seconds) {
    var h = Math.floor(seconds / 3600), m = Math.round((seconds % 3600) / 60);
    return esc(h ? t('hm', { h: h, m: m }) : t('m', { m: m }));
  }
  function money(row) {
    var cur = row.currency || '', amount = number.format(Number(row.amount));
    if (!cur) return esc(amount);
    if (/^\p{Sc}$/u.test(cur)) return esc(cur + amount);
    return esc(/[぀-ヿ一-鿿]/.test(cur) ? amount + cur : amount + ' ' + cur);
  }
  function src(path) { return esc(window.getCosUrl ? window.getCosUrl(path) : path); }
  function avatar(ref, small) {
    return '<img class="avatar' + (small ? ' sm' : '') + '" alt="" src="' + src(ref.avatar || '/static/default_avatar.png') + '">';
  }
  function name(ref) { return esc(ref && ref.name); }
  function card(inner) { return '<div class="card">' + inner + '</div>'; }
  function stat(value, label) { return card('<div class="big">' + value + '</div><div class="label">' + esc(label) + '</div>'); }
  function empty(text) { return '<div class="empty">' + esc(text || t('emptyPage')) + '</div>'; }
  // Museum wall label for the painting behind the page.
  // Without a title it is the compact label used beside the paintings on pages 2–9.
  function plaque(label) {
    return '<div class="plaque' + (label.title ? '' : ' compact') + '">' +
      (label.title ? '<div class="plaque-title">' + esc(t('workQuote', { w: label.title })) + '</div>' : '') +
      '<div class="plaque-line">' + esc(t('after', { work: label.after })) + '</div>' +
      (label.medium ? '<div class="plaque-line"><span class="plaque-key">' + esc(t('medium')) + '</span> ' + esc(label.medium) + '</div>' : '') +
      (label.note ? '<div class="plaque-line plaque-note">' + esc(label.note) + '</div>' : '') +
      (label.foot ? '<div class="plaque-foot">' + esc(label.foot) + '</div>' : '') + '</div>';
  }
  function momentPosts(m) { return m ? m.user_posts + m.character_posts : 0; }
  // A page painted edge to edge: the text block on top, the painting showing below it.
  function scene(kind, inner, label) {
    return '<canvas class="backdrop" data-art="' + kind + '"></canvas><div class="scene-top">' + inner + plaque(label) +
      '</div><div class="spacer"></div>';
  }
  function blank(text) { return card('<div class="label">' + esc(text || t('emptyPage')) + '</div>'); }
  function short(text, max) { var chars = Array.from(String(text || '')); return chars.length > max ? chars.slice(0, max).join('') + '…' : chars.join(''); }
  function within(value, lo, hi) { return value >= lo && value <= hi; }
  function champions(r) {
    var seen = {};
    r.months.items.forEach(function (m) { if (m.top) seen[m.top.id || m.top.name] = true; });
    return Object.keys(seen).length;
  }

  var pages = [
    function cover(r) {
      var meta = r.meta, user = r.user || {}, o = r.overview;
      var time = new Intl.DateTimeFormat(lang, { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' })
        .format(new Date(meta.generated_at));
      return '<canvas class="backdrop" data-art="cover"></canvas>' +
        '<div class="scene-top"><p class="kicker">' + esc(user.name ? t('exhibition', { name: user.name }) : t('exhibitionAnon')) + '</p>' +
        '<h1>' + esc(t('coverTitle', { year: meta.year })) + '</h1></div><div class="spacer"></div>' +
        '<div class="scene-bottom">' + plaque({
          title: t('coverWork', { year: meta.year }), after: t('vanGogh'),
          medium: t('coverMedium', { m: number.format(o.messages), c: number.format(o.characters_met), d: number.format(o.active_days) }),
          foot: meta.final ? t('finalNote', { year: meta.year }) : t('updated', { time: time })
        }) + '</div>';
    },
    function meet(r) {
      var o = r.overview, joined = (r.user || {}).joined, met = o.characters_met;
      var html = '<h1>' + esc(t('meetTitle')) + '</h1><div class="grid stats">';
      if (joined && joined.days) html += stat(n(joined.days), t('joinedDays'));
      html += stat(n(met), t('met')) + stat(n(o.messages), t('messages')) + stat(n(o.active_days), t('activeDays')) +
        stat(n(o.longest_streak.days), t('streak'));
      if (o.characters_new) html += stat(n(o.characters_new), t('newMetLabel'));
      html += '</div>';
      if (o.first_message) {
        var f = o.first_message;
        html += card('<div class="label">' + esc(t('firstMessage')) + '</div><div class="row first">' + avatar(f.target, true) +
          '<div class="grow">' + th('firstTo', { date: day(f.date), time: esc(f.time), name: name(f.target) }) + '</div></div>' +
          (f.excerpt ? '<div class="quote one-line">' + esc(f.excerpt) + '</div>' : ''));
      }
      return scene('sunrise', html, { after: t('monetSunrise'), note: within(met, 1, 7) ? t('sunriseNote', { n: String(met) }) : '' });
    },
    function top(r) {
      var list = r.top_characters.slice(0, 3), html = '<h1>' + esc(t('topTitle')) + '</h1>';
      html += list.length ? '<h2>' + esc(t('topSub')) + '</h2>' + list.map(function (c, i) {
        return card('<div class="row"><div class="rank">' + (i + 1) + '</div>' + avatar(c) +
          '<div class="grow"><div class="name">' + name(c) + '</div><div class="label">' +
          th('msgs', { n: n(c.messages) }) + ' · ' + th('share', { p: percent(c.share) }) +
          ' · ' + esc(t('daysTogether', { n: number.format(c.days) })) + '</div></div></div>');
      }).join('') : blank();
      return scene('sunflowers', html, { after: t('vanGoghSunflowers'), note: list.length ? t('sunflowersNote', { n: String(list.length) }) : '' });
    },
    function months(r) {
      var leads = champions(r);
      var html = '<h1>' + esc(t('monthTitle')) + '</h1>' +
        (r.months.champion_changes ? '<h2>' + esc(t('monthChanges', { n: r.months.champion_changes })) + '</h2>' : '') +
        '<div class="months">' + r.months.items.map(function (m) {
          return '<div class="month' + (m.top ? '' : ' none') + '"><div class="month-head"><span>' + esc(monthLabel(m.month)) + '</span>' +
            (m.top ? '<span>' + n(m.top.messages) + '</span>' : '') + '</div>' +
            (m.top ? '<div class="month-who">' + avatar(m.top, true) + '<span class="name">' + name(m.top) + '</span></div>'
                   : '<div class="label">' + esc(t('notYet')) + '</div>') + '</div>';
        }).join('') + '</div>';
      return scene('haystacks', html, { after: t('monetHaystacks'), note: within(leads, 1, 4) ? t('haystacksNote', { n: String(leads) }) : '' });
    },
    function awards(r) {
      var html = '<h1>' + esc(t('awardTitle')) + '</h1>' + (r.awards.length ? r.awards.map(function (a) {
        return card('<div class="row">' + avatar(a, true) + '<div class="grow"><div class="one-line"><span class="award">' + esc(t('award_' + a.key)) +
          '</span> <b>' + name(a) + '</b></div><div class="label">' + th('award_' + a.key + '_d', { value: n(a.value), to: day(a.to) }) + '</div></div></div>');
      }).join('') : blank(t('awardEmpty')));
      return scene('starry', html, { after: t('vanGoghStarry'), note: within(r.awards.length, 1, 5) ? t('starryNote', { n: String(r.awards.length) }) : '' });
    },
    function time(r) {
      var tm = r.time, html = '<h1>' + esc(t('timeTitle')) + '</h1>';
      if (tm.peak_hour == null) return scene('scream', html + blank(), { after: t('munchScream') });
      var max = Math.max.apply(null, tm.user_hours) || 1;
      var bars = tm.user_hours.map(function (v) { return '<div style="height:' + Math.round(v / max * 100) + '%"></div>'; }).join('');
      var cmax = Math.max.apply(null, tm.calendar) || 1;
      var first = new Date(r.meta.year, 0, 1).getDay();
      var cells = '';
      for (var i = 0; i < first; i++) cells += '<i style="visibility:hidden"></i>';
      tm.calendar.forEach(function (v) {
        cells += '<i style="' + (v ? 'background:var(--accent);opacity:' + (0.25 + 0.75 * v / cmax).toFixed(2) : '') + '"></i>';
      });
      html += '<h2>' + esc(t('peakHour', { h: tm.peak_hour })) + '</h2>' +
        card('<div class="hours">' + bars + '</div><div class="axis"><span>0</span><span>6</span><span>12</span><span>18</span><span>23</span></div>');
      var pair = '';
      if (tm.busiest_day) {
        var b = tm.busiest_day;
        pair += card('<div class="label">' + esc(t('busiest')) + '</div><div class="big">' + day(b.date) + '</div><div class="label">' +
          esc(t('busiestDetail', { n: number.format(b.messages), name: b.top ? b.top.name : '—' })) + '</div>');
      }
      if (tm.latest_night) {
        var l = tm.latest_night;
        pair += card('<div class="label">' + esc(t('latest')) + '</div><div class="big">' + esc(l.time) + '</div><div class="label">' +
          day(l.date) + ' · ' + name(l.target) + '</div>');
      }
      if (pair) html += '<div class="grid">' + pair + '</div>';
      html += card('<div class="label">' + esc(t('calendar')) + '</div><div class="calendar">' + cells + '</div>');
      return scene('scream', html, { after: t('munchScream'), note: tm.latest_night ? t('screamNote', { time: tm.latest_night.time }) : '' });
    },
    function words(r) {
      var w = r.words, html = '<h1>' + esc(t('wordsTitle')) + '</h1>', pair = '';
      if (w.keywords && w.keywords.length) {
        html += card('<div class="pills">' + w.keywords.map(function (k) {
          return '<span class="pill">' + esc(k.word) + ' · ' + n(k.count) + '</span>';
        }).join('') + '</div>');
      } else if (!r.meta.keywords_ready) {
        html += blank(t('keywordsPending'));
      }
      if (w.phrases.length) {
        pair += card('<div class="label">' + esc(t('phrase')) + '</div><div class="big one-line">「' + esc(w.phrases[0].text) + '」</div><div class="label">' +
          esc(t('phraseCount', { n: number.format(w.phrases[0].count) })) + '</div>');
      }
      if (w.sticker) {
        pair += card('<div class="label">' + esc(t('sticker')) + '</div><div class="row"><img class="sticker" alt="" src="' +
          esc('/api/stickers/file?path=' + encodeURIComponent(w.sticker.path)) + '"><div class="label">' + esc(t('stickerCount', { n: number.format(w.sticker.count) })) + '</div></div>');
      }
      if (pair) html += '<div class="grid">' + pair + '</div>';
      if (w.user_characters) html += '<p class="label typed">' + esc(t('typed', { n: number.format(w.user_characters) })) + '</p>';
      if (!w.phrases.length && !(w.keywords && w.keywords.length) && !w.sticker && r.meta.keywords_ready) html += blank();
      return scene('irises', html, { after: t('vanGoghIrises'), note: w.phrases.length ? t('irisesNote', { p: short(w.phrases[0].text, 14) }) : '' });
    },
    function more(r) {
      var tr = r.transfers, it = r.interactions, tiles = [];
      function tile(label, main, detail, wide) {
        tiles.push('<div class="card tile' + (wide ? ' wide' : '') + '"><div class="label">' + esc(label) + '</div><div class="tile-main">' + main + '</div>' +
          (detail ? '<div class="label">' + detail + '</div>' : '') + '</div>');
      }
      function who(ref) { return avatar(ref, true) + '<span class="name">' + name(ref) + '</span>'; }
      if (it.calls) {
        var c = it.calls, lines = '';  // "minor" lines give way on short screens
        if (c.top) lines += '<div>' + esc(t('callTop', { name: c.top.name, n: number.format(c.top.count) })) + '</div>';
        if (c.longest && c.longest.seconds) lines += '<div class="minor">' + th('callLongest', { d: duration(c.longest.seconds), name: name(c.longest) }) + '</div>';
        tile(t('calls'), th('callsDetail', { n: n(c.connected), d: duration(c.seconds) }), lines, true);
      }
      if (tr && tr.received.length) {
        var big = tr.received[0];
        tile(t('received'), tr.received.map(money).join(' / '),
          '<span class="minor">' + th('largest', { amount: money({ currency: big.currency, amount: big.largest.amount }), name: name(big.largest.from) }) + '</span>');
      }
      if (tr && tr.sent.length) tile(t('sent'), tr.sent.map(money).join(' / '), '');
      if (tr && tr.most_generous) {
        var g = tr.most_generous;
        tile(t('generous'), who(g), esc(t('generousDetail', { n: number.format(g.count) })));  // the amounts are in the received tile
      }
      if (it.voice_messages_sent) tile(t('voice'), esc(t('voiceDetail', { n: number.format(it.voice_messages_sent) })), '');
      [['tickled_by', 'tickledBy', 'tickledDetail'], ['user_tickled', 'userTickled', 'userTickledDetail']].forEach(function (k) {
        var ref = it[k[0]];
        if (ref) tile(t(k[1]), who(ref), esc(t(k[2], { n: number.format(ref.count) })));
      });
      var calls = it.calls ? it.calls.connected : 0;
      return scene('cafe', '<h1>' + esc(t('moreTitle')) + '</h1>' + (tiles.length ? '<div class="tiles">' + tiles.join('') + '</div>' : blank()),
        { after: t('vanGoghCafe'), note: within(calls, 1, 16) ? t('cafeNote', { n: String(calls) }) : '' });
    },
    function social(r) {
      var g = r.groups, m = r.moments;
      var html = '<canvas class="backdrop" data-art="pond"></canvas><div class="scene-top"><h1>' + esc(t('socialTitle')) + '</h1>';
      function lines(list) { return '<div class="lines">' + list.map(function (l) { return '<div>' + l + '</div>'; }).join('') + '</div>'; }
      if (!g && !m) html += card('<div class="label">' + esc(t('socialEmpty')) + '</div>');
      if (g) {
        var glines = [esc(t('topGroup', { name: g.top_group.name, n: number.format(g.top_group.messages) }))];
        if (g.chatterbox) glines.push(esc(t('chatterbox', { name: g.chatterbox.name, n: number.format(g.chatterbox.messages) })));
        if (g.best_pair) glines.push(esc(t('bestPair', { a: g.best_pair.members[0].name, b: g.best_pair.members[1].name, n: number.format(g.best_pair.exchanges) })));
        html += card('<div class="label">' + esc(t('groups')) + '</div>' + lines(glines));
      }
      if (m) {
        var mlines = [esc(t('momentPosts', { u: number.format(m.user_posts), c: number.format(m.character_posts) }))];
        if (m.top_poster) mlines.push(esc(t('topPoster', { name: m.top_poster.name, n: number.format(m.top_poster.count) })));
        if (m.top_liker) mlines.push(esc(t('topLiker', { name: m.top_liker.name, n: number.format(m.top_liker.count) })));
        if (m.top_commenter) mlines.push(esc(t('topCommenter', { name: m.top_commenter.name, n: number.format(m.top_commenter.count) })));
        var popular = '';
        if (m.popular_post) {  // inside the same card, to keep the page on one screen
          var p = m.popular_post;
          popular = '<div class="label one-line divided">' + esc(t('popular')) + ' · ' + esc(p.author.name || t('you')) + ' · ' + day(p.date) +
            ' · ' + esc(t('popularDetail', { likes: p.likes, comments: p.comments })) + '</div><div class="one-line excerpt">' + esc(p.excerpt) + '</div>';
        }
        html += card('<div class="label">' + esc(t('moments')) + '</div>' + lines(mlines) + popular);
      }
      return html + plaque({ after: t('monet'), note: t('bridgeNote') }) + '</div><div class="spacer"></div>';
    },
    function summary(r) {
      var key = r.persona.key, o = r.overview, top = r.top_characters[0], kw = r.words.keywords && r.words.keywords[0];
      var stats = [[n(o.messages), t('summaryMessages')], [n(o.active_days), t('summaryDays')]];
      if (r.time.peak_hour != null) stats.push([esc(r.time.peak_hour + ':00'), t('summaryHour')]);
      if (kw) stats.push([esc(kw.word), t('summaryWord')]);
      var who = (r.user || {}).name;
      return '<canvas class="backdrop" data-art="poster"></canvas>' +
        '<div class="scene-top poster-top"><div class="poster-head">' + esc(t('posterHead', { year: r.meta.year })) + '</div>' +
        '<div class="poster-kicker">' + esc(t('personaLabel')) + '</div>' +
        '<div class="poster-title">' + esc(t('workQuote', { w: t('persona_' + key) })) + '</div>' +
        '<div class="poster-desc">' + esc(t('persona_' + key + '_d')) + '</div></div><div class="spacer"></div>' +
        '<div class="scene-bottom ticket-card">' +
        (top ? '<div class="poster-hero">' + avatar(top, true) + '<span class="label">' + esc(t('summaryTop')) + '</span><span class="name">' +
          name(top) + '</span></div>' : '') +
        '<div class="poster-stats">' + stats.map(function (s) { return '<div><b>' + s[0] + '</b><span>' + esc(s[1]) + '</span></div>'; }).join('') +
        '</div><div class="poster-credit">' + esc(t('after', { work: t('seurat') })) + '</div>' +
        '<div class="ticket"><span>' + esc(t('ticket')) + (who ? ' · ' + esc(who) : '') + '</span><span>' +
        esc(t('ticketNo', { year: r.meta.year })) + '</span></div></div>';
    }
  ];

  var deck = document.getElementById('ar-deck');
  var prev = document.getElementById('ar-prev');
  var next = document.getElementById('ar-next');
  var counter = document.getElementById('ar-counter');
  var current = 0, sections = [], paintOptions = null;

  // A painting is sized to its page and told where the text sits, so it can keep those areas calm.
  function paint(section) {
    var canvas = section && section.querySelector('canvas.backdrop');
    if (!canvas || !paintOptions || !window.SakiAnnualArt || canvas.getAttribute('data-painted')) return;
    var w = section.clientWidth, h = section.clientHeight;
    if (!w || !h) return;
    var head = section.querySelector('.scene-top'), foot = section.querySelector('.scene-bottom');
    var padBottom = parseFloat(getComputedStyle(section).paddingBottom) || 0;
    canvas.width = 1080;
    canvas.height = Math.round(1080 * Math.min(2.6, Math.max(0.6, h / w)));
    canvas.setAttribute('data-size', w + 'x' + h);
    var layout = { top: head ? (head.offsetTop + head.offsetHeight) / h : 0, bottom: foot ? foot.offsetTop / h : (h - padBottom) / h };
    try { window.SakiAnnualArt.paint(canvas, Object.assign({ layout: layout }, paintOptions)); }
    catch (e) { /* the page still works without its painting */ }
  }
  // Repaint when the page changes shape (rotation, a resized window), not when a phone toolbar slides in.
  var resizeTimer = null;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      sections.forEach(function (section) {
        var canvas = section.querySelector('canvas.backdrop'), size = canvas ? (canvas.getAttribute('data-size') || '').split('x').map(Number) : [];
        if (size.length < 2) return;
        if (Math.abs(section.clientWidth - size[0]) > 1 || Math.abs(section.clientHeight - size[1]) > size[1] * 0.12) {
          canvas.removeAttribute('data-painted');
          canvas.removeAttribute('data-size');
        }
      });
      paint(sections[current]);
    }, 250);
  });
  prev.textContent = t('prev');
  next.textContent = t('next');

  function show(index) {
    current = Math.max(0, Math.min(sections.length - 1, index));
    sections.forEach(function (section, i) { section.classList.toggle('active', i === current); });
    sections[current].scrollTop = 0;
    counter.textContent = (current + 1) + ' / ' + sections.length;
    prev.disabled = current === 0;
    next.textContent = current === sections.length - 1 ? t('done') : t('next');
    if (location.hash !== '#' + (current + 1)) history.replaceState(null, '', '#' + (current + 1));
    paint(sections[current]);
    var upcoming = current + 1;
    setTimeout(function () { paint(sections[upcoming]); }, 400);  // ready before the next swipe
  }
  window.addEventListener('hashchange', function () {
    var page = parseInt((location.hash || '').slice(1), 10);
    if (sections.length && !isNaN(page) && page - 1 !== current) show(page - 1);
  });
  prev.addEventListener('click', function () { show(current - 1); });
  next.addEventListener('click', function () {
    if (current === sections.length - 1) location.href = '/';
    else show(current + 1);
  });
  document.addEventListener('keydown', function (event) {
    if (!saver.hidden) { if (event.key === 'Escape') closeSaver(); return; }
    if (event.key === 'ArrowRight' || event.key === 'PageDown') show(current + 1);
    if (event.key === 'ArrowLeft' || event.key === 'PageUp') show(current - 1);
  });
  var touch = null;
  deck.addEventListener('touchstart', function (e) { touch = { x: e.touches[0].clientX, y: e.touches[0].clientY }; }, { passive: true });
  deck.addEventListener('touchend', function (e) {
    if (!touch) return;
    var dx = e.changedTouches[0].clientX - touch.x, dy = e.changedTouches[0].clientY - touch.y;
    touch = null;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) show(current + (dx < 0 ? 1 : -1));
  }, { passive: true });

  // Save the current page as an image: build it, show it, then download or share.
  var saveButton = document.getElementById('ar-save'), saver = document.getElementById('ar-saver');
  var saverImg = document.getElementById('ar-saver-img'), saverStatus = document.getElementById('ar-saver-status');
  var saverHint = document.getElementById('ar-saver-hint'), closeButton = document.getElementById('ar-saver-close');
  var shareButton = document.getElementById('ar-saver-share'), downloadButton = document.getElementById('ar-saver-download');
  var saved = null, saving = false, touchScreen = window.matchMedia && matchMedia('(pointer: coarse)').matches;
  saveButton.textContent = t('save');
  saverHint.textContent = t('saveHint');
  closeButton.textContent = t('close');
  shareButton.textContent = t('shareImage');
  downloadButton.textContent = t('download');

  function asFile(blob, fileName) {
    try { return new File([blob], fileName, { type: blob.type || 'image/jpeg' }); } catch (e) { return null; }
  }
  function closeSaver() {
    saver.hidden = true;
    saverImg.hidden = true;
    saverImg.removeAttribute('src');
    if (saved) URL.revokeObjectURL(saved.url);
    saved = null;
    saveButton.focus();
  }
  saveButton.addEventListener('click', function () {
    if (saving || !sections.length || !window.SakiAnnualExport) return;
    saving = true;
    saveButton.disabled = true;
    saver.hidden = false;
    saverImg.hidden = true;
    saverHint.hidden = true;
    shareButton.hidden = true;
    downloadButton.hidden = true;
    saverStatus.textContent = t('saving');
    closeButton.focus();
    var page = current + 1;
    window.SakiAnnualExport.capture(sections[current], { footer: brand + ' · ' + t('coverTitle', { year: config.year }) })
      .then(function (blob) {
        if (saver.hidden) return;  // closed while it was being made
        var fileName = t('fileName', { year: config.year, n: (page < 10 ? '0' : '') + page }) + '.jpg';
        saved = { blob: blob, url: URL.createObjectURL(blob), name: fileName, file: asFile(blob, fileName) };
        saverImg.src = saved.url;
        saverImg.alt = t('savedAlt', { n: page });
        saverImg.hidden = false;
        saverStatus.textContent = '';
        saverHint.hidden = !touchScreen;
        downloadButton.hidden = false;
        shareButton.hidden = !(saved.file && navigator.canShare && navigator.canShare({ files: [saved.file] }));
      })
      .catch(function () { if (!saver.hidden) saverStatus.textContent = t('saveFailed'); })
      .then(function () { saving = false; saveButton.disabled = false; });
  });
  closeButton.addEventListener('click', closeSaver);
  saver.addEventListener('click', function (event) { if (event.target === saver) closeSaver(); });
  downloadButton.addEventListener('click', function () {
    if (!saved) return;
    var link = document.createElement('a');
    link.href = saved.url;
    link.download = saved.name;
    document.body.appendChild(link);
    link.click();
    link.remove();
  });
  shareButton.addEventListener('click', function () {
    if (saved && saved.file) navigator.share({ files: [saved.file] }).catch(function () { /* the person closed the share sheet */ });
  });

  fetch('/api/annual-report?year=' + encodeURIComponent(config.year), { credentials: 'same-origin', cache: 'no-store' })
    .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
    .then(function (data) {
      var report = data.report, g = report.groups, posts = momentPosts(report.moments);
      var met = report.overview.characters_met || 0, calls = report.interactions.calls ? report.interactions.calls.connected : 0;
      paintOptions = {
        key: report.meta.year + '|' + ((report.user || {}).name || ''), brand: brand,
        flowers: Math.max(3, Math.min(14, posts)), clusters: Math.max(3, Math.min(7, (g ? g.active_groups : 0) + 3)),
        boats: Math.max(1, Math.min(7, met)), blooms: Math.max(9, Math.min(14, met + 6)), leads: Math.min(3, report.top_characters.length),
        stacks: Math.max(1, Math.min(4, champions(report))), stars: report.awards.length ? Math.min(5, report.awards.length) : 3,
        calls: calls ? Math.min(16, calls) : 9
      };
      deck.innerHTML = '';
      sections = pages.map(function (render) {
        var section = document.createElement('section');
        section.className = 'page';
        try { section.innerHTML = render(report); } catch (e) { section.innerHTML = empty(); }
        var backdrop = section.querySelector('canvas.backdrop');
        if (backdrop) section.classList.add('scene', 'scene-' + backdrop.getAttribute('data-art'));
        deck.appendChild(section);
        return section;
      });
      var start = parseInt((location.hash || '').slice(1), 10);
      show(isNaN(start) ? 0 : start - 1);
      saveButton.hidden = !window.SakiAnnualExport;
    })
    .catch(function () {
      document.getElementById('ar-loading').textContent = t('loadFailed');
    });
})();
