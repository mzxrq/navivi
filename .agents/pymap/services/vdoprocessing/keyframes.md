# services/vdoprocessing/keyframes.py

## as_clips
Everything that moves (keyframes, a rotation, Pop) is drawn into a transparent `.mov` first and then laid over the video like any other video overlay, so the export's FFmpeg graph stays the same and the pieces still work. With nothing moving it returns the same timeline object. Something that cannot be drawn stays without its movement and the user is told.

## _made
The clip's name is a hash of every position plus the source file's time and size, so an unchanged export uses it again. Its file time must not be touched: the pieces' own keys use it. `_forget_old` in export_pieces.py deletes the ones no longer used.

## _clip
Only as large as the box the thing moves in. Colors are multiplied by alpha while they are turned and sized (else a dark rim), and divided again for qtrle, which holds straight alpha. A picture that does not change from one frame to the next is not drawn again.

## _text_source
A title is drawn by libass on a transparent picture, so its own line animations stay. libass output is already multiplied by alpha. `_letters` first draws it small to find the part in use: 10 s became 2 s for a title of 6 s.

## volume_filter
Nested halves (`if(lt(t,…),…,…)`): FFmpeg refuses a sum of about 100 terms, and then every sound of the batch is lost. `asetnsamples` first, because `eval=frame` sets the volume once per block and a block is up to 0.1 s. Long filters go to FFmpeg in a file (`_graph_args`): a Windows command has a limit.
