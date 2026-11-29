# answer to The MMA — Unfinished Work Report
https://claude.ai/artifact/B5zsPCFhtSwWXXJzBBFcTt

## Built but never verified live

### Python runner (runner.pyw)
seems to be working fine to me

### __analyse

#### intro
this is our highest priority task
it needs to be elevated to a full on feature
right now we have multiple failed attempts to solve the same problem
we need to mmerge them into one fearure
build anew to get rid of engineering debt
i will now describe what we need to do so we can discuss how we can impl this



feature_name: lore_gatherer

* the goal of of-chatting is getting large sums of money through "farms"
with the ultimate goal of providing something special to the fan, in return
* the fans who have been farmed / spend ofen are called ballers
* ballers fall into several tiers
- 1-2k spent => very small baller
- 2-3k spent -> small baller
- 3-5k spent -> baller
- 5=10k spent -> big baller
- >10k spent => insane baller
* as we farm a baller we get to know things about them
such as their preferences, facts about them, what they want
whether theyre happy with what they got or do they feel scammmed
have they been damage controlled, was there fighting/arguing
are they currently broke 

in general what the fuck happened to them, who they are,
how i should chat them etc.

#### tiers of use
there are multiple tiers of info i need

0. notes check -> just a summary of notes
sometimes chatters write long paragraps that could be summarized as

"tits, doggy, heavy-sexter, non-complainer, no-damage-control, card-blocked, notes not mandatory"
this buys me 30 seconds

sometimes chatters leave useless notes or no notes at all

1. the most recent chats

we need to scroll up and check the latest few interactions

there are multiple cases:
* fan bbought a bundle-2 some time ago and said thats it im broke
* fan got farmed, exluded from mass messages and forgotten about -> free forgotten money
* random stuff happened and the guy was forgotten about

2. full/large lore gathering

fans who have spent 10+k and have texted the model extensively developing deep lore
a fuck ton of inside jokes, talking patters etc

#### purpose of use and when it would be executed

i use this when moving accounts
usually i would have to read these chats and get to know these people manually
but i want to automate that process

1. quick info / personal reach out message

i might just need a little idea about who the guy is
so i can determine what to do with him and how to reach out to him
instead of "hey joe" id have "hey joe i watched the show u recommended me lol"
or something related to the roleplay we did so he might actually respond

i would be doing this during the shift, as i work
if we can scroll the chat without using the mouse that would be perfect

2. full or partial analysis

this would be an off shift, possibly even concurrent (i can run multiple infloww windows) analysis
that would be allowed to take multiple hours

3. indirectly-> we can use this to gather data for LLM training
this data shouldnt be discared we should keep records on people
we will build a local farmolijer-like system and use it for keeping track
#2 most important feature to build

#### what needs to be build

##### the core

a script that can scroll up the chat and capture the messages
these would also be used for LLM training and saved somewhere
i should be able to view them in the viewer/something similar
to the viewer we have already

its important that this script NOT use mouse and keyboard if possible
or use keyboard when im not using it (often)

this is important for live info gathering, if this isnt an option
manual off shift scrolling could work

##### assistant scripts 

we will try to automate most of this work but thats work for another time
for example there is an edge case where whole infloww gets slow because so much data 
has been loaded into ram, we would need to close infloww, and resume/finish our work
that sort of stuff
for now i care about the CORE being perfect

we will devote maximum resources to this task

### farmolijer, ballerdb, ???farmfan rework

farmolijer & baller DB were a cloud service meant for my coworkers
none were particularly interested so i shut it down

it had several problems, it was all manual and i had to pay for a service no one used

we need to take the ideas from those programs and rework them into a full on chatting
data-gatherer thingy

this is our #2 most important task after the lore-gatherer 
codename it fandata

what i want is all the good stuff i used to have
* farm logging
* farm reminders
* we could even keep a local discord integration as a side thing so i get DISCORD messages


what i want to build, heres the problem, but i need engineering feedback

everything i write to fans should be recorded
we need full chats as LLM data & so i know what to do with them
(as you can see all of these features will eventually merge into one framework that reuses tooling
but rn we are just trying to get anything to work)

this is basically just a message recorder combined with a file we keep for fans
as u can see the __analyzer would have access to this too

ugh i feel like that was a worthless description

#### MM Gatherer (^!k)

this one just flat out didnt work

i just noticed that in discord i can just search for !mm
and its going to pop up to the side 

mm_gatherer_1.png shows it all
i search for the !mm

you read the masses, collect them
[optional]you also collect chatter name, date and maybe even rank (using the icon or color)
then when you reach the bottom you click next

#### uhh i need to think about this 
Sales tally (^!s) -> how does it work
PPV picker (^!p) -> how does it work
Shift recorder (shiftlog) -> how does it work
Live Trainer (^!y) -> what is this
Suggestions (^!d) tightened prompt -> what is this
Hotstring manager overloads -> what is this
Infloww strip geometry  -> what is this
macOS half of portable/ -> abanndoned, we will never support MacOS

OCR capture fix: a wrapped message ships as several snd() calls what does this mean

we are completaly abandoning web_view unless its an embedded web app
dont depete the files just treat that as shelved cosmetics