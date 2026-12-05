require ["envelope", "subaddress", "fileinto", "imap4flags"];
if allof (envelope :detail "to" "sent", envelope :user "to" "admin", envelope :domain "to" "relevo.now") {
  fileinto :flags "\\Seen" "Sent";
  stop;
}
