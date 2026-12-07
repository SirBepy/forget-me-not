# Not done: harder tests and a fix round queued

## Their words

Typed to me (two long dashes written here as hyphens, because the commit check refuses them):

> To be clear, considering that you're saying we're pretty much done - correct me if I'm wrong - are you saying that we're pretty much done with everything, that it's working, and that we got the best possible thing we could get? Or are you saying we're somewhere further, that we're not as far in the development phase?
>
> Basically, what I'm trying to tell you is that if we are as dumb as you seem to claim we are, because we got six out of six, then I'd say the next step is to add more sophisticated and difficult tests and just keep improving on it over and over. Once we really can't think of anything else to work on, then we can consider if there are any other features that I mentioned previously that we want to add. It might also be a good idea to look into our to-dos because I see that we have seven, and I'm not sure if maybe we should work on any of them soon.

Answers on helper agents' cards not yet logged, from the daemon's log.

On the icon helper's cards:

> The speech pedal is an interesting idea, but I wouldn't go with it, especially because right now it doesn't look like a speech pedal at all. So people will just think it's a little bug, a little issue. With leaves, I think unnecessary detail. Two layers, I think, is unnecessary detail and makes it look more confusing. Night tile looks pretty cute, but I don't think that's it because it doesn't necessarily screen that it's a flower. Soft or veined is probably the way to go. Maybe before we make the last choice, you want to iterate on that one last time, and then we can actually lock in our answer.

> Review everything first, I'm not in a rush to push everything. We can push everything later.

> I think I definitely don't want to go deep. I don't know about the big center, probably not. I think maybe just soft or soft outlined. I don't think we need the veins. But before we lock in our answer, let's just also look through what it would look like if we changed the center, because I don't love the center for any of them. It just looks kinda weird.

> B. Yellow dot

> Soft

> Good

On the plugin round 3 helper's card:

> Settings + a CLAUDE.md line

On the tool comparison helper's cards:

> No way theyre all failing so much, lets find more solutions where they are succeeding, so that we see their strengths too and then we compare their strengths against our solution

> 5 tools plus 3-4 new ones

> There's no way that our one plugin is already out of the box better than all the other solutions that are out there. Something is wrong. Okay, we are judging based off of some criteria, but let's see what they are doing better that we're not doing better. I refuse to believe that with one generation of planning and building, we already made the best possible solution. Figure out what it is that they succeed at. Make those kinds of tests and see if our plugin succeeds in those tests as well.
>
> I think we need to expand a number of tests as well. But also, what is this own test tool plain code RS thing? I don't understand what that is. Also, stop writing it there; rather, write it in a preview for me so I can see it nicer than this little image thing that you were doing.

> Fix the junk note, Block a command that keeps failing (note: I agree that we should block a command that keeps failing, but not necessarily forever. I think maybe every once in a while, maybe like every month or so, we can try a command again. Or maybe sometimes it's only going to be blocked temporarily, so we should really keep that in mind.
>
> But then also more importantly, if there is truly no command that we can use to actually do everything that we need, we recheck all the blocked commands one more time. For example, let's say a month ago we decided that command A doesn't work, and then a week ago we decided that command B doesn't work, and now we're trying and even C doesn't work, but C was the last possible command we could do. In that case, we should check A and B again.), Why do you not suggest remembering what was diagnosed and fixed? You're saying that's a strength of Claude, but why is that not something that you suggest? Is it because it is too complicated or because it leaves room for error?

## What I did

I told them we are not done: the 6 of 6 was on the stories the plugin was built against, and the comparison helper's 11 newer tests show the plugin passing 5 and failing 6, one try each. I added to the run plan: a helper that fixes the two wrong checks and measures all 15 stories, a helper that writes harder tests, a fix round after those, and a step for me to decide on the next round. I dropped the queued README polish helper, which had not started, so it can run after the improving is over. The first two helpers showed as working.

## Files changed

this entry only

## Where it stands

Not finished: the helpers are running or queued.
