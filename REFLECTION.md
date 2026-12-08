# Reflection

## Question 1
In Section 2 of my proposal, I described browsing a collection this way: “Search by card name or number, filter by rarity or variant, and sort by estimated price or quantity.” I misjudged which controls I’d finish for that workflow. The final app lets users search by name or card number and sort by estimated price. It doesn’t have a dedicated rarity or variant filter or a quantity sort. I noticed the differences when I reviewed the finished project against the assignment requirements. I decided to add pagination so bigger collections would be easier to browse, and I kept the existing search and sort. I tested it in the browser and confirmed the collection showed 12 entries on the first page and the remaining entries on the next page.

Artifact: Approved proposal, Section 2, “Browse a collection,” and pagination commit ca3c1d4.

## Question 2
Claude originally made users pick which card to offer from a dropdown. It worked in my test, but after using it I realized I’d have to scroll through the whole list every time I wanted to offer a specific card from a large collection. I asked Claude to replace the dropdown with a search box. The updated version only shows my cards that have a free copy, and I can search by card name or number. Once I pick a result, I can check the exact printing and grade in the preview before sending the offer. That change mattered because choosing the right card is one of the main steps in making a trade.

Artifact: docs/verification/phase-08.md, “Round 2: an offer search instead of the dropdown.”

## Question 3
I’m least confident about how consistently the live scanner works with photos that are hard to read. In the live test through the finished app, Grok read OP07-109 from a clear photo, and the app showed 11 printings. I was able to choose and save the Luffy TR printing. That tells me the full workflow works with that photo, but I still don’t know how often it will work with glare, blurry photos, or similar-looking printings. If I had more time, I’d test a set of photos where I already know the correct card and printing. I’d track how often Grok reads the correct card number and, separately, how often the correct printing appears in the results. That would help me tell whether a failure came from the photo scan or the catalog search.

Artifact: docs/research/live-provider-checks.md, LC-08.

## Question 4
In my earlier Applicant Tracking System project, I worked on rules that controlled which stage an application could move to, including what happens when a job is closed or a user submits an outdated action. In the card tracker, I carried that idea into trading by making the allowed actions depend on the trade’s current state. A pending offer doesn’t reserve a card, accepting it reserves both copies, and the cards only move after both collectors confirm receipt. One thing I did differently was test what happens when two actions overlap. The Phase 11 test checks that two collectors confirming receipt at the same time still produce only one swap. I could also test the normal trade flow in the browser using two separate accounts.

Artifacts: The ATS’s stale-action checks and docs/verification/phase-11.md in the card tracker.