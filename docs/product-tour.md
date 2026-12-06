# Product tour: HeyGen scripts

The "Take a Tour" button plays one avatar video per language. The tour pauses the video after each step,
highlights the part of the interface the avatar is talking about, and continues on Next. The engine is shared
(`frontend/src/components/tour/`); each language only has its own video, subtitle lines and timings
(`tour-script.ts`).

Steps, in this order in both languages:

| # | Step | Highlighted |
|---|------|-------------|
| 1 | Intro | nothing (avatar centred) |
| 2 | Map | the map half |
| 3 | Ask | the message box |
| 4 | Weights | the Weights button in the header |
| 5 | Alerts | the Alerts (bell) button in the header |
| 6 | Closing | nothing (avatar centred) |

## What to generate in HeyGen

Two videos, `tour-en.mp4` and `tour-he.mp4`, each under 60 seconds (target 50–55).

- **Avatar and framing:** the same avatar, look and framing in both. Head and shoulders, face centred. The tour
  crops the video to a 4:5 portrait from the centre, so keep hands and anything important near the middle.
- **Format:** landscape 16:9 at the highest resolution the plan allows.
- **Background:** plain and dark, ideally `#14181A` (graphite). No props or text.
- **Captions:** off. The tour draws its own subtitles, so burned-in captions would appear twice.
- **Pauses:** one paragraph per step, as below. Between paragraphs insert a pause of about 0.7 s with HeyGen's pause
  control (in the script editor) or `<break time="0.7s"/>`. The tour stops the video inside these pauses, so they
  must be there.
- **Voice:** the same voice for both languages, at normal speed.
- **Before you spend a generation:** check the estimated duration in the editor and listen to the preview if it is
  available, especially the names (Moveo, Wonderful, Yuval Boker, StormIQ). If a name sounds wrong, change only that
  word's spelling.
- **Captions file:** if HeyGen offers a caption (.srt) download for the finished video, send it too. Otherwise the
  timings will be measured from the audio.

Put the files in `frontend/public/tour/` (or send them over). The tour already works without them, using the
subtitles alone.

## English script (paste into HeyGen)

About 122 words, roughly 50–53 seconds with the pauses.

```
Hey Moveo and Wonderful teams! I'm Yuval Boker, and I'd love to give you a quick tour of StormIQ, the platform I've built. Let's get started!

<pause 0.7s>

This map tracks forty U.S. distribution hubs. Switch between Long-term exposure and the Next seventy-two hours, or click any hub.

<pause 0.7s>

Ask anything here, typed or spoken. Every figure is checked against the source data. We leave the guessing to weather forecasters.

<pause 0.7s>

Care more about hurricanes than heat waves? Open Weights, and all forty hubs re-rank instantly.

<pause 0.7s>

And when a hub's risk changes, Alerts lets you know. Ideally before your trucks do.

<pause 0.7s>

That's StormIQ! Thank you for your time and for the opportunity. I hope you enjoy exploring the platform as much as I enjoyed building it.
```

Replace each `<pause 0.7s>` line with HeyGen's pause (do not paste it as text).

If "StormIQ" comes out wrong, write it as `Storm I.Q.`. If "Moveo" sounds wrong, try `Mo-veh-oh`.

## Hebrew script (paste into HeyGen)

Nikud is on every word, so the voice has no guesses to make. Numbers are spelled out and the brand names are
written phonetically. The first-person lines avoid the present tense ("I hope"), which is gendered in Hebrew:
"אֶשְׂמַח אִם" (I'd be glad if) is used instead.

```
הֵיי, צִוְתֵי מוֹבֵאוֹ וְוַנְדֶּרְפוּל! אֲנִי יוּבַל בּוֹקֶר, וְאֶשְׂמַח לַעֲשׂוֹת לָכֶם סִיּוּר קָצָר בִּסְטוֹרְם אַיי קְיוּ, הַפְּלַטְפוֹרְמָה שֶׁבָּנִיתִי. בּוֹאוּ נַתְחִיל!

<pause 0.7s>

הַמַּפָּה מַצִּיגָה אַרְבָּעִים מֶרְכְּזֵי הַפָּצָה בְּאַרְצוֹת הַבְּרִית. עִבְרוּ בֵּין חֲשִׂיפָה לִטְוָח אָרֹךְ לְשִׁבְעִים וּשְׁתַּיִם הַשָּׁעוֹת הַקְּרוֹבוֹת, אוֹ לַחֲצוּ עַל כָּל מֶרְכָּז.

<pause 0.7s>

שַׁאֲלוּ כָּאן כָּל שְׁאֵלָה, בִּכְתָב אוֹ בְּקוֹל. כָּל נְתוּן נִבְדָּק מוּל מְקוֹר הַמֵּידָע. אֶת הַנִּחוּשִׁים נַשְׁאִיר לַחַזָּאִים.

<pause 0.7s>

הוֹרִיקָנִים מַדְאִיגִים אֶתְכֶם יוֹתֵר מִגַּלֵּי חֹם? פִּתְחוּ אֶת הַמִּשְׁקָלִים, וְהַדֵּרוּג שֶׁל כָּל אַרְבָּעִים הַמֶּרְכָּזִים יִתְעַדְכֵּן מִיָּד.

<pause 0.7s>

וּכְשֶׁהַסִּיכּוּן בְּמֶרְכָּז מִשְׁתַּנֶּה, הַהַתְרָעוֹת יְעַדְכְּנוּ אֶתְכֶם. רָצוּי לִפְנֵי שֶׁהַמַּשָּׂאִיּוֹת יָשִׂימוּ לֵב.

<pause 0.7s>

זֶה סְטוֹרְם אַיי קְיוּ! תּוֹדָה רַבָּה עַל הַזְּמַן וְעַל הַהִזְדַּמְּנוּת. אֶשְׂמַח אִם תֵּהָנוּ לַחְקֹר אֶת הַפְּלַטְפוֹרְמָה כְּמוֹ שֶׁנֶּהֱנֵיתִי לִבְנוֹת אוֹתָהּ.
```

Pronunciation of the names, for checking the preview:

| Written | Should sound like |
|---------|-------------------|
| מוֹבֵאוֹ | "Mo-ve-o" (Moveo) |
| וַנְדֶּרְפוּל | "Wan-der-ful" (Wonderful) |
| יוּבַל בּוֹקֶר | "Yu-val Bo-ker" |
| סְטוֹרְם אַיי קְיוּ | "Storm I Q" (StormIQ) |

If the Hebrew voice reads a brand name better in English letters, replace only that word with `Moveo`,
`Wonderful` or `StormIQ`.

The on-screen subtitles use the same words without nikud, with digits and the names in English letters
(`frontend/src/components/tour/tour-script.ts`).

## The recordings

The delivered videos are in `frontend/public/tour/` (1280×720, 25 fps; English 43.0 s, Hebrew 49.8 s). The avatar is a
portrait centred in the frame, so the tour's 4:5 crop shows it without the side bars or the HeyGen watermark.

The Hebrew recording differs from the script above (an extra line about the speaker's Hebrew, and freer wording), so
the subtitles in `tour-script.ts` follow the recording, not the script. Timings were measured from the files:
speech stretches by silence detection (`ffmpeg silencedetect`, -35 dB), each stretch transcribed to check the words,
and every step cut placed inside a true silence (-50 dB) so the avatar stops between sentences. To re-time after a
new recording, update `cut` and the line times for that language; nothing else changes.
