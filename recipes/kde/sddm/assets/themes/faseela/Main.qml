// Faseela SDDM theme — plain login screen in the Faseela brand colours:
// deep lapis #0F196C, gold #EBC156, cream #F4EBD3, gold palm logo over the
// Faseela wallpaper (both from faseela-branding, a run dependency).
//
// Why a Faseela theme instead of the bundled maya theme: maya is a
// solid-colour material theme with no background-image support at all, so
// the rel 3 theme.conf.user wallpaper override never showed (plain blue
// #303F9F), and its accent colours painted the reboot/shutdown buttons
// pink (#FF4081 / #FF80AB). Maya also always shows SDDM's LayoutBox;
// on the Wayland greeter SDDM's keyboard backend returns an empty layout
// list (waylandkeyboardbackend.cpp init() is a stub), so the box fell
// back to a broken flag and the literal text "zz". Here the layout row
// shows the real greeter layouts (EN / Arabic, Alt+Shift toggles in the
// kwin_wayland greeter compositor, which reads them through --locale1)
// and only uses LayoutBox if SDDM ever populates the list.

import QtQuick 2.0
import SddmComponents 2.0

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#0F196C"

    LayoutMirroring.enabled: Qt.locale().textDirection == Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    readonly property color lapis: "#0F196C"
    readonly property color gold: "#EBC156"
    readonly property color cream: "#F4EBD3"

    property int sessionIndex: session.index

    TextConstants { id: textConstants }

    Connections {
        target: sddm
        onLoginSucceeded: {
            prompt.text = textConstants.loginSucceeded
            prompt.color = gold
        }
        onLoginFailed: {
            prompt.text = textConstants.loginFailed
            prompt.color = "#ff8a80"
            password.text = ""
            password.focus = true
        }
        onInformationMessage: {
            prompt.text = message
            prompt.color = "#ff8a80"
        }
    }

    Background {
        anchors.fill: parent
        source: config.background
        fillMode: Image.PreserveAspectCrop
        onStatusChanged: {
            if (status == Image.Error && source != config.defaultBackground)
                source = config.defaultBackground
        }
    }

    Rectangle {
        id: card
        width: 400
        height: column.height + 56
        anchors.centerIn: parent
        color: lapis
        border.color: gold
        border.width: 1
        radius: 8
        opacity: 0.96

        Column {
            id: column
            anchors.centerIn: parent
            width: parent.width - 56
            spacing: 14

            Image {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 96
                height: 96
                source: "/usr/share/pixmaps/faseela.png"
                fillMode: Image.PreserveAspectFit
                smooth: true
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "Faseela"
                color: cream
                font.pixelSize: 30
                font.bold: true
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: textConstants.welcomeText.arg(sddm.hostName)
                color: cream
                font.pixelSize: 15
            }

            Text {
                id: clock
                anchors.horizontalCenter: parent.horizontalCenter
                color: gold
                font.pixelSize: 14
                function update() {
                    text = Qt.formatDateTime(new Date(), "dddd, dd MMMM yyyy  HH:mm")
                }
                Component.onCompleted: update()
                Timer {
                    interval: 10000
                    running: true
                    repeat: true
                    onTriggered: clock.update()
                }
            }

            Text {
                id: prompt
                anchors.horizontalCenter: parent.horizontalCenter
                text: textConstants.prompt
                color: cream
                font.pixelSize: 14
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
                width: parent.width
            }

            TextBox {
                id: username
                width: parent.width
                height: 38
                text: userModel.lastUser
                font.pixelSize: 15
                color: cream
                textColor: lapis
                borderColor: gold
                focusColor: gold
                hoverColor: gold
                KeyNavigation.backtab: shutdownButton
                KeyNavigation.tab: password
            }

            PasswordBox {
                id: password
                width: parent.width
                height: 38
                font.pixelSize: 15
                color: cream
                textColor: lapis
                borderColor: gold
                focusColor: gold
                hoverColor: gold
                tooltipBG: lapis
                tooltipFG: cream
                KeyNavigation.backtab: username
                KeyNavigation.tab: loginButton
                Keys.onPressed: {
                    if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                        sddm.login(username.text, password.text, sessionIndex)
                        event.accepted = true
                    }
                }
            }

            Button {
                id: loginButton
                width: parent.width
                height: 40
                text: textConstants.login
                font.pixelSize: 16
                font.bold: true
                color: gold
                activeColor: gold
                pressedColor: "#d9ae3f"
                textColor: lapis
                borderColor: lapis
                KeyNavigation.backtab: password
                KeyNavigation.tab: session
                onClicked: sddm.login(username.text, password.text, sessionIndex)
            }

            Row {
                width: parent.width
                spacing: 10

                Text {
                    width: 84
                    height: 34
                    text: textConstants.session
                    color: cream
                    font.pixelSize: 14
                    verticalAlignment: Text.AlignVCenter
                }

                ComboBox {
                    id: session
                    width: parent.width - 94
                    height: 34
                    model: sessionModel
                    index: sessionModel.lastIndex
                    font.pixelSize: 14
                    color: cream
                    textColor: lapis
                    borderColor: gold
                    focusColor: gold
                    hoverColor: gold
                    menuColor: cream
                    arrowIcon: "images/angle-down.svg"
                    KeyNavigation.backtab: loginButton
                    KeyNavigation.tab: rebootButton
                }
            }

            Row {
                width: parent.width
                spacing: 10

                Text {
                    width: 84
                    height: 34
                    text: textConstants.layout
                    color: cream
                    font.pixelSize: 14
                    verticalAlignment: Text.AlignVCenter
                }

                // SDDM's Wayland keyboard backend populates no layouts, so
                // LayoutBox would render its "zz" fallback. The greeter
                // compositor (kwin_wayland --locale1) really has us+ara
                // with Alt+Shift toggling, so say exactly that. If a
                // future SDDM fills the list, show the real selector.
                Text {
                    visible: keyboard.layouts.length == 0
                    height: 34
                    text: "EN / العربية (Alt+Shift)"
                    color: cream
                    font.pixelSize: 14
                    verticalAlignment: Text.AlignVCenter
                }

                LayoutBox {
                    visible: keyboard.layouts.length > 0
                    width: 110
                    height: 34
                    font.pixelSize: 14
                    color: cream
                    textColor: lapis
                    borderColor: gold
                    focusColor: gold
                    hoverColor: gold
                    menuColor: cream
                    arrowIcon: "images/angle-down.svg"
                }
            }

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 36

                Item {
                    id: rebootButton
                    width: rebootRow.width
                    height: 40
                    visible: sddm.canReboot
                    Row {
                        id: rebootRow
                        spacing: 8
                        Rectangle {
                            width: 40
                            height: 40
                            radius: 20
                            color: gold
                            Image {
                                anchors.centerIn: parent
                                width: 24
                                height: 24
                                source: "images/reboot.svg"
                                smooth: true
                            }
                        }
                        Text {
                            height: 40
                            text: textConstants.reboot
                            color: cream
                            font.pixelSize: 15
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: sddm.reboot()
                    }
                    Keys.onPressed: {
                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                                || event.key === Qt.Key_Space) {
                            sddm.reboot()
                            event.accepted = true
                        }
                    }
                    KeyNavigation.backtab: session
                    KeyNavigation.tab: shutdownButton
                }

                Item {
                    id: shutdownButton
                    width: shutdownRow.width
                    height: 40
                    visible: sddm.canPowerOff
                    Row {
                        id: shutdownRow
                        spacing: 8
                        Rectangle {
                            width: 40
                            height: 40
                            radius: 20
                            color: gold
                            Image {
                                anchors.centerIn: parent
                                width: 24
                                height: 24
                                source: "images/power.svg"
                                smooth: true
                            }
                        }
                        Text {
                            height: 40
                            text: textConstants.shutdown
                            color: cream
                            font.pixelSize: 15
                            verticalAlignment: Text.AlignVCenter
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: sddm.powerOff()
                    }
                    Keys.onPressed: {
                        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                                || event.key === Qt.Key_Space) {
                            sddm.powerOff()
                            event.accepted = true
                        }
                    }
                    KeyNavigation.backtab: rebootButton
                    KeyNavigation.tab: username
                }
            }
        }
    }

    Component.onCompleted: {
        if (username.text === "")
            username.focus = true
        else
            password.focus = true
    }
}
