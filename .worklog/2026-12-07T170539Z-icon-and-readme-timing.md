# Icon helper started, README timing asked

## Their words

Typed to me:

> btw, lets spin up a tiny subchat to just make a icon for this project, and then honestly when thats done, should we already start making a readme with /pretty-readme or do we wait until we are fully done with everything before we do that?

Answers they gave on helper agents' cards, gathered from the app's decision log. Some of the earlier direction talk ones were not logged before; a few repeat an earlier entry.

### On the direction-talk helper's cards

> All six, each one solid

> The plugin's code or you, never Claude

> A separate check after each turn

> Two layers, drop not mask, We should point out that this isn't a perfect solution though, and we should already build in a third potential layer which is unbiased chat being asked. Hey could this be a key or something valuable? The reason why I'm saying this is because in the past it has happened to me that because Claude has made of big SVG or something. It has generated a whole lot of random characters and so one point the character start looking like API keys. So my current implementation kept flagging this as a security issue when in reality there was no issue. So maybe if the script finds anything it then asks an unbiased chat. Hey, could this be an API key or do you think it might be better if we talk to the original chat asking? Hey, do you think this could be a valuable security thing that we shouldn't leak?

> Separate check, must name the source

> Are you talking about the times when I'm asking for something that we decided against
> Or when you're doing something against what we decided

> After the first break, To me it makes more sense from the start but to check it with a subagent first? What do you think? Or do you still suggest your idea is better

> After the first break

> Start building, keep talking, i dont think we should freeze tonight necessarily
> first we will see where we are at, then we will determine if we should freeze

> But, if we do it for every tool + result, wont that be expensive... and slow?
> wouldnt that bloat the context?
> 
> If we were to do every tool, i wonder if myb we just keep spawning new teeny tiny chats whose sole purpose is to figure out if this is allowed

> yes absolutely, we always try to be as deterministic as possible, but i wonder if myb we should always have a tiny judge chat anyway?
> i wonder how capable a low high effort haiku chat could be?
> would it be able to catch stuff like that?
> should i even trust something like that?
> 
> main thing im worried about is wasting tokens unnecessarily...
> because whenever you start a new chat, it loads a lot of resources you might not want to load, like the CLAUDE.md files or skills or whatever else you might have in your setup...

> Same ladder, measured

> End on proof, ask when unsure, yeah, because i feel like even if i tell you "lets work on this"
> i might forget we said "hold it off until may"
> so unless i say something that directly contradicts the previous setup rule, like "lets work on this, ignore the may thing i said previously"
> then i believe we should just check with me when youre unsure
> 
> and to be clear
> if i tell you to do something that contradicts me
> and you dont ask (and either you do or dont listen to my request)
> to me it counts as a failure

> Find related, judge, Claude asks, to be clear, even then for the "ignore the may thing"
> i want you to point it out in a chat or something like
> "Plan changed: (or smth like that) previously said xyz, but now changed mind and doing zyx"

> Only after a fix is seen working

> Propose replacements, never append clashes, I think it could be handy to have an archive though
> So the line is never truly lost
> We still have the record in case it can ever be necessary
> 
> But to be clear, this record would be not immediately accessible
> This should not be something that the AI immediately reads or thinks about or keeps in its context. It's only something that we are able to find or maybe in some cases he needs a little bit more context if he doesn't fully understand
> I have built a lot of systems where this kind of way of thinking has been working where the main idea is that we don't give the AI all the knowledge but we give the AI the ability to gain any knowledge that it needs

> By place and match, plus a short map, exactly, that's exactly what I was hoping for to begin with. I was hoping for a kind of node tree where, obviously, you get a lot of rules you get always, but then most of the rules are hidden away behind a bunch of if statements.
> 
> If you're working on APIs, any kind of APIs, then you should be looking at all of the API-related rules. Why would you be looking at any of the API rules and try to follow them if we're not looking at API rules?
> 
> The only thing is, we need to be very careful about how we store these rules and hooks and whatever. I don't know, because this kind of thing could be very handy down the line, not because of rules, but because of knowledge on the project.
> 
> Am I straying away from the topic a little bit, or do you think I am basically still both understanding and agreeing with what you're trying to say?

> Yeah, exactly. That's what I was also thinking, but that's why the mind should work differently.
> 
> I wasn't picturing that inside of each folder we would have a different kind of file, and in that file we would have different rules or whatever. Rather, we would have a dedicated folder or something where we would save all of the important details on the project.
> 
> I would essentially want to work like an Obsidian Zettelkasten network, where, sure, some things could be separated based on "in this folder, we do this," but more often than not, projects don't work like that. Rather, we say that whenever we are integrating any kind of API work, we check this kind of thing, we check this kind of file, and so on and so forth.
> 
> Does that make any sense? Oh, I already see that you suggested folders and topics. Exactly, that's what I meant. More often than not, it's not even going to be about folders. It's going to be about topics.
> 
> Oh, I see that you're mentioning now the linked notes. Why don't you think that linked notes are better? Linked notes seem to be most accurate. Keep in mind that I could leave my PC running the entire time until Wednesday, so I do believe we still have the time to build this.
> 
> Unfortunately, it is true that I keep not having time to talk about it with you because I keep doing family-related stuff, but I'm here now. We can talk about it a bit more now, and then, when I go to sleep in about half an hour to an hour, you can actually start implementing whatever we have so far.
> 
> How far do you think we are until we can actually start implementing? How many more questions do you think we have? To be clear, I want us to be asking as many questions as possible. I want us to be thinking about this as much as possible, but I just want to see a progress report.

> Topics open, links to dig, But wait, do you really think that it would be difficult for a model to read and maintain these Zettelkastens? What if we made a dedicated chat that would do that kind of thing? What if we made sure that we always had a chat that would do that?
> 
> One thing that I'm thinking of is that the easiest way, probably, to do this is that, at the end of a chat (on compacting or on closing, or whatever), it goes through all of this. It goes through all of your conversations and everything, and then tries to make sense of it and tries to note it all down.
> 
> However, we also need to keep in mind that there are some users that don't want to close chats, or that there are users that don't want to run a closed chat skill or something. Maybe they just want that within the same chat that you talked about, where he already learns everything. At that point, the closed skill idea isn't really ideal, but if it were to be updating the data the entire time, that would be too slow.
> 
> At that point, it might be best if we always just have a separate chat that does that kind of work. Maybe constantly have a new chat to note all of these down. Maybe every one, every single message, you spawn a new chat that does this, and then maybe every 10, it just reconciles it. Or is that too much?

> After about 10 new notes, Yeah lets first test if its possible
> I do think 10 is too many though
> I wonder if we should lower it
> I also wonder if we can make it update on idle? Like myb we do it every x minutes
> We check "have there been any new msgs" and if so, then we do it?
> /rate-it

> 7/10: about 3 notes, small tidy (note: the issue here tho is what if he says smth important and he doesnt reach 3 mshs so it doesnt get saved), 8/10: both, plus a lock, Are you sure we shouldnt think about the scenario in which a user stopped messaging?
> Wrote one msg and then left?

> Catch up at the next start, Thats a bomb idea
> Myb then we could increase it to like 5?
> Idk what do you think?
> 
> Lets /iterate-it on this entire topic
> How many until we tidy
> And is there anyrhing else that needs impeoving here
> Obviously we agree we wont do it based on time
> But do you fully agree with the idea of having another agent do this?

> Keep P6, write update 2, maybe we start building what we got, and you assume a lot
> but in the meanwhile, while the other subchat is building it, me and you can still keep talking about this (for as long as im awake)

> Read in, propose a tidy once, I wonder if we turn it into a skill that we suggest the user to use the first time they open up a project?
> Or would it myb be even better if we do it whenever we detect new changes in claude.md?
> 
> Like
> Im thinking
> What if a coworker doesnt use this plugin
> But changes the CLAUDE.md
> 
> He should be told
> Oh btw going forward, use this plugin
> And then we extract the stuff from CLAUDE.md in our files
> 
> I have heard that we are in the era of smaller CLAUDE.md files again
> So maybe we should cater to that

> Automatically, whenever it changed

> Project settings offer the install

> Lets not abandon anything
> You're notoriously known to be bad at time estimates
> 
> Speaking of
> Add a to-do for me in the ~/.claude that we should look for skills or make our own that makes you better at estimating time


### On the kit-spike helper's cards

> API key


### On the direction-talk helper's cards

> Explained in chat, approved by prompt

> Named person, else the speaker

> Failing command becomes an instruction, Back a rule with a real check, Retire rules that never matter (note: im not super sold on this idea though... i wonder if it makes more sense to rather archive it?
> never delete it?
> plus
> i feel like it might not even be necessary to archive it...
> we can make it that the rule only gets read when a certain thing is being worked on (that was the whole idea)
> so at that point, if we set this rule up properly, we shouldnt have to worry about it bloating our context or somethign, since... it shouldnt even be read until its necessary... right?)

> Finished, you can tell main chat to keep building, but i wouldnt say we are done yet, id now want you to spawn multiple subagents and have them check your plan
> atleast 5 subagents
> 
> and see if they see any issues theyd fix

> lets keep /iterate-it on it until we see there are no more good suggestions being given
> 
> when you are done getting all suggestions, run the suggestions by me again

> so close to being done

> Approve by edit, proven changes direct, In -p, apply judged replacements, Only rules you stated ever stop, Stale-instruction check, core, One question per session start, Withheld-secret stub, Cost line per session, /nsit list, end, pause + digest

> Finished, But still have 5 subgents review the plan and see if there's anything they'd suggest add change or if there's something straight up wrong and bad or inefficient

> Judged swaps never touch enforced rules (note: im not sure i understand what this means, give me an example), Keep an hour for a clean final run, we can work on the video later, lets first work on everything else


### On the tool-compare helper's cards

> what kind of 2 critical known flaws?
> am i protected considering itll be in its own container?


### On the direction-talk helper's cards

> Keep it


### On the tool-compare helper's cards

> Run all 5


### On the plugin-round-1 helper's cards

> uuuuugh how did this happen?
> i didnt want to have to rotate them...
> why are you suggesting i rotate them tho?
> Why not just delete that transcript?

> Delete it, no rotating


### On the reconvene helper's cards

> Yes, read them in round 2

> All three

> Claude commits them with the work, I was thinking that commits for knowledge should never happen within a commit itself, but rather it should always be its own commit, just like a simple commit with a timestamp. Maybe we let people configure it any way they want. Maybe we make it so that they choose whether they want to be committed with the commits they're already making? Do they want to be committed as soon as it's done being edited? How often do they want to poll to get the latest versions or whatever? Also, I think we talked about this a little bit, but what did we say about the idea of it always being on its own branch, all knowledge being on its own branch? I think we said that was a bad idea, and I don't remember why.

> Wait
> Before you do anything
> Have the main chat reopen the main planning chat
> And adk him what we agreed on was there a good reason to not have a special branch for just the knowledge?

> (No answer provided)


### On the direction-talk helper's cards

> Same branch now, own branch later


### On the reconvene helper's cards

> just talked about it with the direction talk
> we agreed it should be on the same branch taht the user is on

> Setting, default: with your commits


### On the tool-compare helper's cards

> wow
> how are the stories failing that much, are we sure we implemented the other solutions properly?


### On the reconvene helper's cards

> Finished

## What I did

I started one helper agent to make an icon, with them picking from a few options on its card; it showed as working. I checked the run plan: build round 2 and the tool comparison were running and round 3 was queued. I found that a to-do they had asked for on a direction talk card, about better time estimates, had not been filed, and filed it in their global backlog outside this repo. I asked them on a card when to do the README polish.

## Files changed

- a to-do in their global backlog (outside this repo)
- this entry

## Where it stands

Waiting for their answer on the README; the icon and build helpers are running.
