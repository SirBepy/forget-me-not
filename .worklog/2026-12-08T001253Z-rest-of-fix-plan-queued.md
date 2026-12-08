# Rest of the agreed fix plan queued

## Their words

No message typed to me since the last entry. Answers on helper agents' cards, from the daemon's log (long dashes written as hyphens).

On the tool-compare helper's cards:

> Good, We will keep iterating. We will fix any downside we have until all of our tests are passing. My plan is that if we currently have five tests that are passing, we keep rerunning the other tests until they are working. We keep iterating on them, fixing them, and then testing them. Only once we've cleared that all of them are working should we rerun all of the tests at the same time just to make sure that none of the previous tests have been broken. Then we can talk about maybe adding new tests.
>
> But all in all, yeah, this is not good. I'm glad you're actually showing me this because I doubted that in just one planning session and building session we already got the best possible thing.
>
> Okay, show me questions that you have for each of the issues. Iterate on solutions with subagents. Like, spawn and use subchats to be doing this, obviously in a platinum chat. Let's have subagents iterate on the solutions, and then ultimately we can see - I can tell you which ones I actually do want to keep and which ones I don't.

> Remember what was diagnosed and fixed, Read AGENTS.md as rules (note: I wonder if it could be better, maybe to rather parse it initially but not keep reading it as rules indefinitely), Forget completely (note: By an AI, but rather it should have some input from us, right? Or do you think it might be better to let AI completely? Delete something but always checks it with more than one subagent first?)

> I think in an ideal world we would have had a personal store within plug-in to begin with and that might be something that we work on soon
> But for now, I do think that the easiest thing would be to have a knowledge folder inside of our global Claude folder
> Do you agree?

> Wait for a notes branch, I don't think this is that much of a failure though if I'm entirely honest

> At once if one clear match

> Read live, each line once, But is there much of a point of doing this considering that isn't agents MD meant to be read initially anyway?

> Personally, I don't think this is a big deal. I guess there should be good reasoning behind it if previously the command failed and now I tell you to run that command then sure. I do think you should just run it again... but if previously I told you not to run a command and then I tell you to run a command... you should ask me. Hey are you sure you want to run this command?
>
> Does that make sense
> Do you agree with my logic?
>
>
> If previously the command just didn't work multiple times and I keep asking you to run this command and every time I ask you the command cant run. Then maybe best thing that we can do is that after yhis happens a few times... Tell me hey just so you know I don't actually run your command that you ask me for. I run this other command because the command that you asked me for doesn't actually work
>
> Do u agree with this or do u think we should myb immediately tell me "btw u told me to run this so i ran it, but last time it didnt work and this time it didnt work, so going forward, ill do it this way"
>
> One thing we have to remember is that from real world scenario, something that has happened to me in the past is that you tell me that I don't have an API key or something and then I correct you and tell you where the API key is
> This gets very annoying because in the future the next like few sessions you're going to keep telling me that I don't have an API key setup purely because one initial guy thought that I didn't have an API key

> Okay but what if this kind of thing only happens on my PC and not on anybody else's? Maybe because I use Windows and somebody else uses Mac but maybe even because both of us use the same operating system but it just randomly doesn't work the exact same way. And at this point maybe stuff that's coming from your coworkers co-workers should not be as impactful
> Thoughts?

> I think that if we ask once then that might be annoying, especially because I don't know how it works in Claude code. But in my app when you ask a question, you're not necessarily blocked and you can't keep working. But I'm pretty sure that in Claude code he can't keep working if he asks a question with a question card, right?
> So that point we are pausing an entire workflow because of a silly little confirmation card
>
> Tell me if I'm right or wrong and I think it might be a lot better if a one point at the end we tell him. Hey, by the way, these were all the things that I assumed should be kept as rules. Maybe as they're being added we immediately tell the user but at the end we give him a summary or something
>
> Thoughts?

> Build the folder now

> I don't use an agentsMD fold file, so I don't know how the setup usually looks like. I don't know if an agentsMD should be used without it being linked to the ClaudeMD file. How about this? By default, we do it when Claude reads it, but if the plugin is installed for the first time, we check if there's an agentsmd file. If there is, and it's not automatically read, we ask him: "Hey, going forward, do you want us to always open up and read the agentsmd file?" Because for all we know, the user might no longer use the agentsmd file, or maybe it's a deprecated file.
> what do you think?

> Run it, tell the history, Change the temperature; that's what I said because I think my way is debateably the right way.

> Inform only, It could inform us and it might warn the AI. So, if it thinks that between two approaches they are both equally good, but one of them didn't work for our coworker, then maybe we immediately just go for the second approach. But if there is no clearly equal or better approach of doing things, then first we check if it also fails for us before we just blindly start accepting that it doesn't work for the coworker. We should also keep a log of how many times a coworker setup matched ours. This should most likely be in the global config, in the global knowledge folder.

> Follow it and say so, Maybe when you're done with everything you could ask, do I want to do this thing? I think it depends. If it's something like a linter or something that's not considered as good practice, then we should just do it and warn the user. But obviously, if it's something for like pushing, deploying, deleting, or whatever, or something bigger, then yeah, I agree we shouldn't do it. I only now realize that is exactly what you suggested.

> Yes, that way

> Also the match count, This kind of data could be useful whenever we are justifying whether we should listen to the coworker's failure or not. By that, I mean if we see that it says that for the coworker it didn't work when he ran this command, then we should know that most likely it wouldn't work for us, and we should trust the coworker's setup more. Do you not think that would be valuable? Because I don't think it would take up much space, and yet it could be valuable to show.

> Block like project rules, When you say "much more to build," what do you mean by that exactly? How much more would it actually really truly add? I can't imagine it adding more than a few hours. Am I wrong about my estimate?
>
> Obviously, project rules should trump global rules, but if the two rules clearly contradict, then it might be worth checking with the human which direction we want to go in. We will remember that going forward in your global rules that although you have this global rule, we drop it for this specific project.
>
> dont you agree that its better that way?

> As always, ask three subagents to verify the plan. I think this looks good, but would this plan even make sure that we solve every single test that we failed? Let's first make sure that our plan would do that, and then we actually implement it and try it out.

## What I did

A daemon notice said the fix helper had used 62% of its context. The tool comparison helper had finished, saying a build should start on the fix plan they approved. I checked the running fix helper's branch: it has built part of that plan. I added to the run plan a second fix round for the rest of the plan, a third for what still fails plus one full test run, and a last step for me (README polish, review, push, features if there is time). I moved the finished comparison todo to done.

## Files changed

this entry only

## Where it stands

Not finished: the first fix round is running, the other two are queued.
