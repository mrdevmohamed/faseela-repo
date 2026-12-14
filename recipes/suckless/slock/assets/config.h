/* Faseela slock configuration: lapis screen, gold while typing.
 * Based on upstream slock 1.6 config.def.h. */
/* user and group to drop privileges to */
static const char *user  = "nobody";
static const char *group = "nogroup";

static const char *colorname[NUMCOLS] = {
	[INIT] =   "#0F196C",     /* after initialization */
	[INPUT] =  "#EBC156",   /* during input */
	[FAILED] = "#CC3333",   /* wrong password */
};

/* treat a cleared input like a wrong password (color) */
static const int failonclear = 1;
