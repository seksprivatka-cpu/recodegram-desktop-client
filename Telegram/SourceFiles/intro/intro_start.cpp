/*
This file is part of Telegram Desktop,
the official desktop application for the Telegram messaging service.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "intro/intro_start.h"

#include "lang/lang_keys.h"
#include "intro/intro_phone.h"
#include "boxes/abstract_box.h"
#include "boxes/owpengram_connecting_box.h"
#include "owpengram/owpengram_servers.h"
#include "ui/layers/generic_box.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "main/main_account.h"
#include "main/main_app_config.h"
#include "main/main_domain.h"
#include "core/application.h"
#include "core/branding.h"
#include "intro/intro_widget.h"

namespace Intro {
namespace details {

StartWidget::StartWidget(
	QWidget *parent,
	not_null<Main::Account*> account,
	not_null<Data*> data)
: Step(parent, account, data, true) {
	setMouseTracking(true);
	setTitleText(rpl::single(Branding::AppName.utf16()));
	setDescriptionText(tr::lng_intro_about());
	show();
}

void StartWidget::submit() {
	account().destroyStaleAuthorizationKeys();

	// Auto-connect: skip the server-selection screen entirely and connect
	// straight to the bundled RecodeGram fork server. As soon as the
	// connection is live, drop the user into phone-number login. A Cancel
	// button on the connecting box always lets the user back out.
	const auto server = Owpengram::OfficialServer();
	Owpengram::ApplyServerToAccount(&account(), server);

	const auto weak = base::make_weak(this);
	const auto cancel = std::make_shared<Fn<void()>>();
	const auto box = Ui::show(Box<ConnectingBox>(crl::guard(weak, [=] {
		if (*cancel) {
			(*cancel)();
		}
	})));
	*cancel = Owpengram::WaitForServerConnection(&account(), server, crl::guard(weak, [=](bool ok) {
		if (!weak) {
			return;
		}
		if (ok) {
			if (box) {
				box->closeBox();
			}
			goNext<PhoneWidget>();
		} else if (box) {
			box->showFailed();
		}
	}));
}

rpl::producer<QString> StartWidget::nextButtonText() const {
	return tr::lng_start_msgs();
}

rpl::producer<> StartWidget::nextButtonFocusRequests() const {
	return _nextButtonFocusRequests.events();
}

void StartWidget::activate() {
	Step::activate();
	setInnerFocus();

	// RecodeGram fork: start connecting as soon as this step is shown, so the
	// server-selection menu is never displayed and adding an account goes
	// straight to the connecting box and phone login without an extra click.
	if (!_autoConnectStarted) {
		_autoConnectStarted = true;
		crl::on_main(this, [=] { submit(); });
	}
}

void StartWidget::setInnerFocus() {
	_nextButtonFocusRequests.fire({});
}

bool StartWidget::hasBack() const {
	return getData()->enterPoint != EnterPoint::Start
		|| Core::App().domain().maybeLastOrSomeAuthedAccount() != nullptr;
}

} // namespace details
} // namespace Intro
