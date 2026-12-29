# Hours open a queue, and staff can override them until the hours next change

A queue's hours are its open times: the `TimeInterval` rows that are not
cancelled. A queue is open when one of its open times includes the present.
Staff can open or close it by hand against those hours. That override ends the
first time that the hours open or close after staff set it. Then the hours
decide again. A queue with no hours stays as staff set it, and starts closed.

So a queue opened ten minutes early closes when the hours end. A queue closed
early opens with its next hours. Nobody must remember to undo an override.

Closed stops new entries only. The students who wait keep their place, and staff
work through them.

The queue holds the override and the time that staff set it, not the time that
it ends. The app finds the end from the open times each time it reads the queue.
Then a change to the hours also moves the end of the override.

## Considered Options

- **Open while a staff member is online.** Staff must remember to go offline.
  And students would learn whether staff are there, not when the queue opens.
- **A switch on each queue, either hours or by hand.** A queue with hours could
  then not open early or close early without a change to its settings.
- **An edit to the open times.** To close early, the app could cut the present
  open time short. But a calendar sync replaces that open time, so the queue
  would open again.
- **An override that stores when it ends.** Each change to the hours would have
  to correct it. A queue opened by hand before it had any hours would stay open
  after its first hours ended.
- **A job that opens and closes each queue.** A late or stopped job would leave
  a queue in the wrong state.

## Consequences

- Nothing runs when the hours open or close a queue, so no signal tells the
  client. The API gives the time of the next change, and the client reads the
  queue again at that time.
- To delete an open time that has started can remove the change that ended an
  override. The override must be cleared first, or it holds again.
- Open times that touch count as one. A queue closed early stays closed through
  all of them.
