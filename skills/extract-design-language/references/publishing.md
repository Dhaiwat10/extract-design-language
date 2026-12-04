# Privacy, credit, and anything that leaves the machine

An extraction touches two things that belong to other people: the reference's owner's work, and whatever personal data the reference happens to show. Both are handled the same way: study freely, keep the raw material local, and publish only what you made.

## Personal data

Screen recordings and screenshots are full of it: the user's name, avatar, messages, contacts, account numbers, what they listened to or bought, notification banners, the time and place. Logged-in web pages too.

- Raw frames, stills, crops and per-scene reports live in `work/` and `evidence/` and stay on the machine.
- Tokens, type samples, previews, component READMEs, the brand book and the storyboard use invented content. Replace real names, titles and numbers with made-up ones of the same shape, and describe scenes generically ("a greeting with the viewer's name").
- Do not send frames or personal details to outside services (image search, font identification sites, pastebins).

## The source's own material

The goal is a language to build new work in, not a copy of the product.

Leave out of everything you write and build:

- the logo, wordmark, app icon and other brand marks (use a plain shape where a mark sat);
- artwork, photos, illustrations, video, album or product images (use flat or gradient placeholders);
- the original copy, beyond a few short generic examples needed to describe the voice;
- font files, and proprietary font names presented as if they ship with the system. Name the original face in the brand book if you know it, then specify an open stand-in tuned to match.

What you may keep is what you measured and wrote: values, proportions, rules, and components rebuilt from scratch with placeholder content.

Do not build a page that could pass as the original product or as something its owner published.

## Credit the source

Name where the language came from, plainly. Leaving the name out does not make the work more original; it hides its origin, and users expect it to be there.

- Put a credit in the brand book's first paragraph, in `tokens.json` under `meta.credit`, in any README, in the footer of any page, and in a repository's description:

  > An unofficial study of Acme's onboarding. Not affiliated with or endorsed by Acme.

- If the reference is itself a study or clone of something else, credit both: the page you studied, and the product it says it is based on, affiliated with neither.
- If you do not know what the reference is, do not guess. Write the credit with an obvious blank ("An unofficial study of [name the app]…") and tell the user to complete it before sharing.
- Naming the source is attribution. It is not the same as using its branding: the name appears as plain text in a credit, never as a logo, in the title treatment, or anywhere it could read as the owner speaking.

## Before anything is published

Publishing means anything that leaves the machine: pushing to a repository, deploying a page, creating a shared document or artifact, posting a link. Ask the user first, and say what will be visible to whom. A private repository or a private artifact still needs a yes, and making either public is a separate yes.

Set the project up so the safe thing is the default:

```
# .gitignore
work/
evidence/
*.mp4
*.mov
```

Then check, in this order:

1. **Files:** list exactly what will be published. No frames, stills, crops, scene reports or the reference itself.
2. **Strings:** search everything publishable for the personal names, titles and numbers you saw in the reference, and for source copy carried over by accident. Keep a private list while you work (`evidence/source-strings.txt`, one phrase per line; for a website, the page's visible text) and run `python3 <skill>/scripts/check_strings.py evidence/source-strings.txt <folder>`. Type samples in `tokens.json` and text in previews are the usual places; invented samples drift towards what you just read, so run it even when you believe everything is invented.
3. **Images:** every image in a preview is a placeholder you made.
4. **History:** if it is a git repository, check every commit, not only the current files. Something committed once and deleted is still published.
5. **Credit:** the unofficial credit is present wherever a reader lands first.
6. **Brand:** no logo, wordmark or proprietary font file anywhere.

Tell the user what you checked and what you found, then publish only what they approved.

## If the user wants more than this allows

Sometimes the user asks for the real logo, the real copy, or a pixel-faithful clone "for a demo". Rebuild the design language as far as they like, and say plainly that the marks, artwork, copy and fonts are the owner's and stay out; offer placeholders shaped like the originals. If the reference is the user's own product, none of this section's limits on source material apply: it is theirs, and you can use their assets as they direct. The personal-data rules still apply.
